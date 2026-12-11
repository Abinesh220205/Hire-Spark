"""Evaluate candidate code against test cases in an isolated subprocess.

Isolation: separate interpreter (-I), no inherited env, CPU/memory rlimits, wall-clock timeout,
temp working directory. For production, run this in a container/gVisor worker instead.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

IS_POSIX = os.name == "posix"
if IS_POSIX:  # `resource` (CPU/memory limits) does not exist on Windows
    import resource


def _child_env(extra: dict | None = None) -> dict:
    """Minimal environment for the sandboxed child. Windows needs SYSTEMROOT for Python/Node to start."""
    env = dict(extra or {})
    if not IS_POSIX:
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
    return env

RUNNER = r'''
import json, sys
src, fn, cases = json.load(open("payload.json"))
ns = {}
results = []
try:
    exec(compile(src, "<candidate>", "exec"), ns)
    f = ns[fn]
except Exception as e:
    print(json.dumps({"error": f"{type(e).__name__}: {e}"})); sys.exit(0)
for c in cases:
    try:
        out = f(*json.loads(json.dumps(c["args"])))
        results.append({"ok": out == c["expected"] or (isinstance(out, float) and abs(out - c["expected"]) < 1e-9)})
    except Exception as e:
        results.append({"ok": False, "error": f"{type(e).__name__}: {e}"})
print(json.dumps({"results": results}))
'''


def _limits():
    if not IS_POSIX:
        return
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))


def run_python(source: str, fn: str, cases: list[dict]) -> dict:
    if len(source) > 20000:
        return {"passed": 0, "total": len(cases), "error": "Submission too large"}
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "payload.json"), "w") as fh:
            json.dump([source, fn, cases], fh)
        with open(os.path.join(tmp, "runner.py"), "w") as fh:
            fh.write(RUNNER)
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "runner.py"], cwd=tmp, capture_output=True, text=True,
                timeout=6, env=_child_env(), preexec_fn=_limits if IS_POSIX else None,
            )
        except subprocess.TimeoutExpired:
            return {"passed": 0, "total": len(cases), "error": "Time limit exceeded"}
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return {"passed": 0, "total": len(cases), "error": (proc.stderr or "Runtime error")[-300:]}
    if "error" in data:
        return {"passed": 0, "total": len(cases), "error": data["error"]}
    passed = sum(1 for r in data["results"] if r["ok"])
    return {"passed": passed, "total": len(cases), "error": next((r.get("error") for r in data["results"] if r.get("error")), None)}


def run_sql(query: str, schema: str, expected: list[list]) -> dict:
    q = query.strip().rstrip(";")
    low = q.lower()
    # read-only: a single SELECT / WITH statement
    if ";" in q or not (low.startswith("select") or low.startswith("with")):
        return {"passed": 0, "total": 1, "error": "Only a single SELECT statement is allowed"}
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(schema)
        conn.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, 31) else sqlite3.SQLITE_DENY)
        rows = [list(r) for r in conn.execute(q).fetchall()]
    except Exception as exc:
        return {"passed": 0, "total": 1, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        conn.close()

    def norm(rs):
        return [[round(c, 4) if isinstance(c, float) else c for c in r] for r in rs]

    ok = norm(rows) == norm(expected)
    return {"passed": int(ok), "total": 1, "error": None if ok else "Result set does not match expected output"}


JS_RUNNER = r"""
const fs = require("fs");
const [src, fn, cases] = JSON.parse(fs.readFileSync("payload.json", "utf8"));
const vm = require("vm");
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);
let f;
try {
  const ctx = vm.createContext({ console: { log() {} } });
  vm.runInContext(src + "\n;this.__fn = typeof " + fn + " === 'function' ? " + fn + " : undefined;", ctx, { timeout: 2000 });
  f = ctx.__fn;
  if (!f) throw new Error("Function " + fn + " is not defined");
  const results = cases.map((c) => {
    try {
      const out = vm.runInContext("__f.apply(null, __a)", Object.assign(ctx, { __f: f, __a: JSON.parse(JSON.stringify(c.args)) }), { timeout: 2000 });
      return { ok: eq(JSON.parse(JSON.stringify(out === undefined ? null : out)), c.expected) };
    } catch (e) { return { ok: false, error: String(e).slice(0, 200) }; }
  });
  console.log(JSON.stringify({ results }));
} catch (e) { console.log(JSON.stringify({ error: String(e).slice(0, 200) })); }
"""


def run_javascript(source: str, fn: str, cases: list[dict]) -> dict:
    """Run JavaScript in a fresh `node` process inside a vm context (no require/process/fs exposed to candidate code)."""
    node = shutil.which("node")
    if not node:
        return {"passed": 0, "total": len(cases), "error": "JavaScript runner is not available on this server"}
    if len(source) > 20000:
        return {"passed": 0, "total": len(cases), "error": "Submission too large"}
    if not fn.isidentifier():
        return {"passed": 0, "total": len(cases), "error": "Invalid function name"}
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "payload.json"), "w") as fh:
            json.dump([source, fn, cases], fh)
        with open(os.path.join(tmp, "runner.js"), "w") as fh:
            fh.write(JS_RUNNER)

        def limits():
            if not IS_POSIX:
                return
            resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
            resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))

        try:
            proc = subprocess.run([node, "runner.js"], cwd=tmp, capture_output=True, text=True, timeout=8,
                                  env=_child_env({"PATH": os.path.dirname(node)}), preexec_fn=limits if IS_POSIX else None)
        except subprocess.TimeoutExpired:
            return {"passed": 0, "total": len(cases), "error": "Time limit exceeded"}
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return {"passed": 0, "total": len(cases), "error": (proc.stderr or "Runtime error")[-300:]}
    if "error" in data:
        return {"passed": 0, "total": len(cases), "error": data["error"]}
    passed = sum(1 for r in data["results"] if r["ok"])
    return {"passed": passed, "total": len(cases), "error": next((r.get("error") for r in data["results"] if r.get("error")), None)}


def run_code(language: str, source: str, fn: str, cases: list[dict]) -> dict:
    return run_javascript(source, fn, cases) if language == "javascript" else run_python(source, fn, cases)


# ====================================================================== stdin/stdout programs in 5 languages
LANGS = {
    "python": {"label": "Python 3", "file": "main.py"},
    "javascript": {"label": "JavaScript (Node)", "file": "main.js"},
    "java": {"label": "Java", "file": "Main.java"},
    "c": {"label": "C", "file": "main.c"},
    "cpp": {"label": "C++", "file": "main.cpp"},
}

STARTERS = {
    "python": "import sys\n\ndef main():\n    data = sys.stdin.read().split()\n    # write your solution here\n\nmain()\n",
    "javascript": 'const input = require("fs").readFileSync(0, "utf8").split("\\n");\n// write your solution here\n',
    "java": "import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        Scanner sc = new Scanner(System.in);\n        // write your solution here\n    }\n}\n",
    "c": "#include <stdio.h>\n\nint main() {\n    // write your solution here\n    return 0;\n}\n",
    "cpp": "#include <bits/stdc++.h>\nusing namespace std;\n\nint main() {\n    // write your solution here\n    return 0;\n}\n",
}


def available_languages() -> dict[str, bool]:
    return {
        "python": True,
        "javascript": bool(shutil.which("node")),
        "java": bool(shutil.which("javac") and shutil.which("java")),
        "c": bool(shutil.which("gcc")),
        "cpp": bool(shutil.which("g++")),
    }


def _tool_env(tmp: str) -> dict:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": tmp, "TMPDIR": tmp, "LANG": "C.UTF-8"}
    if not IS_POSIX:
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
    return env


def _prog_limits(memory: bool):
    def apply():
        if not IS_POSIX:
            return
        resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
        resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024 * 1024, 2 * 1024 * 1024))  # caps what a program can write (incl. stdout file)
        if memory:  # the JVM reserves a lot of virtual memory; it is capped with -Xmx instead
            resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    return apply


def _norm_out(text: str) -> list[str]:
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def run_program(language: str, source: str, tests: list[dict], reveal: int = 0) -> dict:
    """Compile (if needed) and run `source` against stdin/stdout test cases.

    `reveal` = how many leading tests may show input/expected/actual (sample tests); the rest report pass/fail only.
    """
    total = len(tests)
    fail = lambda msg: {"passed": 0, "total": total, "error": msg, "results": []}
    if language not in LANGS:
        return fail("Unsupported language")
    if not available_languages().get(language):
        return fail(f"{LANGS[language]['label']} is not installed on this server")
    if len(source) > 30000 or not source.strip():
        return fail("Submission is empty or too large")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, LANGS[language]["file"])
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(source)
        env = _tool_env(tmp)
        try:
            if language == "python":
                cmd = [sys.executable, "-I", LANGS[language]["file"]]
            elif language == "javascript":
                cmd = [shutil.which("node"), LANGS[language]["file"]]
            else:
                if language == "java":
                    build = [shutil.which("javac"), "-nowarn", "Main.java"]
                    cmd = [shutil.which("java"), "-Xmx256m", "-Xss64m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "Main"]
                elif language == "c":
                    build = [shutil.which("gcc"), "-O2", "-o", "prog", "main.c", "-lm"]
                    cmd = [os.path.join(tmp, "prog")]
                else:
                    build = [shutil.which("g++"), "-O2", "-std=c++17", "-o", "prog", "main.cpp"]
                    cmd = [os.path.join(tmp, "prog")]
                b = subprocess.run(build, cwd=tmp, capture_output=True, text=True, timeout=30, env=env)
                if b.returncode != 0:
                    return fail("Compilation failed:\n" + (b.stderr or b.stdout)[:700])
        except subprocess.TimeoutExpired:
            return fail("Compilation timed out")
        results, passed, first_error = [], 0, None
        timeout = 8 if language == "java" else 4
        for idx, t in enumerate(tests):
            out_path = os.path.join(tmp, f"out{idx}.txt")
            item: dict = {}
            try:
                with open(out_path, "wb") as out_fh:
                    proc = subprocess.run(cmd, cwd=tmp, input=t["input"], stdout=out_fh, stderr=subprocess.PIPE, text=True,
                                          timeout=timeout, env=env, preexec_fn=_prog_limits(language in ("python", "c", "cpp")) if IS_POSIX else None)
                actual = open(out_path, encoding="utf-8", errors="replace").read(20000)
                ok = proc.returncode == 0 and _norm_out(actual) == _norm_out(t["expected"])
                if proc.returncode != 0:
                    item["error"] = ("Runtime error: " + (proc.stderr or f"exit code {proc.returncode}"))[:300]
            except subprocess.TimeoutExpired:
                actual, ok = "", False
                item["error"] = "Time limit exceeded"
            item["ok"] = ok
            if idx < reveal:
                item.update(input=t["input"], expected=t["expected"], actual=actual[:500])
            passed += ok
            first_error = first_error or item.get("error")
            results.append(item)
    return {"passed": passed, "total": total, "error": first_error, "results": results}

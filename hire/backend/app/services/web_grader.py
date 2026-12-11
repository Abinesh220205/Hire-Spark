"""Grade HTML / CSS answers by checking the parsed document against a list of rules (no browser needed)."""
import re
from html.parser import HTMLParser

VOID = {"img", "input", "br", "hr", "meta", "link"}


class _Doc(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict, str]] = []  # (tag, attrs, text)
        self.stack: list[int] = []
        self.css = ""
        self._in_style = False

    def handle_starttag(self, tag, attrs):
        if tag == "style":
            self._in_style = True
            return
        self.tags.append((tag, {k: (v or "") for k, v in attrs}, ""))
        if tag not in VOID:
            self.stack.append(len(self.tags) - 1)

    def handle_endtag(self, tag):
        if tag == "style":
            self._in_style = False
        elif self.stack and self.tags[self.stack[-1]][0] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if self._in_style:
            self.css += data
            return
        for i in self.stack:  # text counts for every open ancestor
            t, a, txt = self.tags[i]
            self.tags[i] = (t, a, txt + data)


def _norm(v: str) -> str:
    return re.sub(r"\s+", " ", v.strip().lower()).replace("#fff;", "white").rstrip(";")


COLOR_ALIASES = {"#fff": "white", "#ffffff": "white", "#000": "black", "#000000": "black", "#f00": "red", "#ff0000": "red"}


def _val(v: str) -> str:
    v = _norm(v)
    return COLOR_ALIASES.get(v, v)


def _css_rules(css: str) -> list[tuple[list[str], dict]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        props = {}
        for decl in body.split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                props[k.strip().lower()] = _val(v)
        rules.append(([s.strip().lower() for s in sel.split(",")], props))
    return rules


def grade_web(source: str, checks: list[dict]) -> dict:
    doc = _Doc()
    try:
        doc.feed(source[:30000])
    except Exception:
        return {"passed": 0, "total": len(checks), "error": "Could not parse the HTML", "results": []}
    rules = _css_rules(doc.css)
    results = []
    for c in checks:
        kind, tag = c["type"], c.get("tag", "").lower()
        ok = False
        if kind == "tag":
            ok = any(t == tag for t, _, _ in doc.tags)
        elif kind == "count":
            ok = sum(1 for t, _, _ in doc.tags if t == tag) == c["equals"]
        elif kind == "text":
            ok = any(t == tag and c["contains"].lower() in txt.lower() for t, _, txt in doc.tags)
        elif kind == "attr":
            for t, attrs, _ in doc.tags:
                if t == tag and c["attr"] in attrs and ("equals" not in c or attrs[c["attr"]].strip().lower() == c["equals"].lower()
                                                         or c["equals"].lower() in attrs[c["attr"]].lower().split()):
                    ok = True
        elif kind == "css":
            want = _val(c["value"])
            sel = c["selector"].lower()
            ok = any(sel in sels and props.get(c["property"].lower()) == want for sels, props in rules)
        results.append({"ok": ok})
    return {"passed": sum(r["ok"] for r in results), "total": len(checks), "error": None, "results": results}

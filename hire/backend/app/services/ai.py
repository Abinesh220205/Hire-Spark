"""AI interviewer. Uses the Anthropic API when ANTHROPIC_API_KEY is set, otherwise a
deterministic rubric so the platform works offline and results stay explainable."""
import json
import re

from ..config import get_settings

settings = get_settings()

INTERVIEW_LENGTH = 10

GENERIC_QUESTIONS = [
    "Walk me through a project you are proudest of. What problem did it solve and what was your role?",
    "Describe a difficult bug you fixed. How did you find the root cause?",
    "How do you make sure your code is correct and maintainable? Mention testing and code review.",
    "Tell me about a time you had to learn a new technology quickly. How did you approach it?",
    "How would you design a REST API for {topic}? Which endpoints, validation and error handling would you include?",
    "Explain how you would secure a web application that handles user logins and personal data.",
    "What happens, step by step, between typing a URL into a browser and seeing the page?",
    "How would you find and fix a slow database query in production?",
    "Describe how you would design a system for {topic} that must handle ten times more traffic next year.",
    "Tell me about a disagreement with a teammate on a technical decision. How was it resolved?",
    "How do you decide what to log, and how do you debug an issue you cannot reproduce locally?",
    "Explain the difference between authentication and authorization, and how you would implement both.",
    "What is your approach to estimating a task and handling a deadline that is at risk?",
    "Describe how you would review a pull request from a junior colleague.",
    "How do you handle errors and retries when calling an unreliable external service?",
    "Explain how you would write tests for a feature that depends on a database and a third-party API.",
    "What trade-offs would you consider when choosing between a SQL and a NoSQL database for {topic}?",
    "Tell me about something you built that failed or was thrown away. What did you learn?",
    "How would you explain caching to a non-technical person, and where would you use it in {topic}?",
    "What does clean code mean to you? Show how you would refactor a 300-line function.",
]

SKILL_TEMPLATES = [
    "Explain a concept in {s} that you used recently, and a mistake people commonly make with it.",
    "What are the strengths and limitations of {s}? When would you choose something else instead?",
    "Describe a performance or reliability problem you could hit when using {s} and how you would prevent it.",
    "How do you test code that uses {s}? Give a concrete example.",
    "Walk me through a small feature you would build with {s} for {topic}, from design to deployment.",
    "What are the security pitfalls when working with {s}?",
    "How would you debug a production issue involving {s}? List the first three things you would check.",
    "Compare {s} with an alternative you know. What would make you pick one over the other?",
]


def _norm(q: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", q.lower()).strip()


def _fallback_questions(job_title: str, skills: list[str], exclude: set[str], n: int, seed: int) -> list[str]:
    import random

    rnd = random.Random(seed)
    topic = job_title or "the role"
    pool: list[str] = []
    skills = skills[:6] or ["the role's core technology"]
    templates = SKILL_TEMPLATES[:]
    for k, tpl in enumerate(templates):  # round-robin so every skill is covered before any template repeats
        for j, sk in enumerate(skills):
            pool.append(tpl.format(s=sk, topic=topic) if (k + j) % 2 == 0 else "")
    pool = [q for q in pool if q]
    rnd.shuffle(pool)
    generic = [g.format(topic=topic) for g in GENERIC_QUESTIONS]
    rnd.shuffle(generic)
    picked: list[str] = []
    seen = set(exclude)
    # ~6 role/skill questions and ~4 general ones, alternating, never repeating or reusing a past question
    sources = [pool, generic]
    i = 0
    while len(picked) < n and (pool or generic):
        src = sources[0 if i % 5 < 3 else 1]
        i += 1
        while src:
            q = src.pop()
            if _norm(q) not in seen:
                seen.add(_norm(q)); picked.append(q)
                break
        else:
            if not pool and not generic:
                break
    return picked


def _llm_questions(job_title: str, description: str, skills: list[str], exclude: list[str], n: int) -> list[str] | None:
    if not settings.anthropic_api_key:
        return None
    try:
        import anthropic

        msg = anthropic.Anthropic(api_key=settings.anthropic_api_key).messages.create(
            model="claude-sonnet-5-5", max_tokens=1500,
            messages=[{"role": "user", "content":
                       f"You are a technical interviewer. Write exactly {n} DIFFERENT interview questions for the role '{job_title}'. "
                       f"Skills: {', '.join(skills) or 'general'}. Job description: {description[:1500]}\n"
                       "Mix: about 6 technical/scenario questions on the listed skills, 2 system-design or debugging, 2 behavioural. "
                       "Each question must be answerable in 2-4 minutes, self-contained, and must NOT repeat or paraphrase any of these earlier questions:\n- "
                       + "\n- ".join(q[:120] for q in exclude[-40:]) + '\nReply ONLY with a JSON array of strings.'}])
        data = json.loads(re.search(r"\[.*\]", msg.content[0].text, re.S).group(0))
        qs = [str(q).strip() for q in data if isinstance(q, str) and 15 <= len(q.strip()) <= 500]
        return qs
    except Exception:
        return None


def build_questions(job_title: str, description: str, skills: list[str], exclude: list[str] | None = None, seed: int = 0, n: int = INTERVIEW_LENGTH) -> list[str]:
    """Exactly `n` unique questions, none of which the candidate has been asked before (`exclude`)."""
    ex = {_norm(q) for q in (exclude or [])}
    out: list[str] = []
    seen = set(ex)
    for q in _llm_questions(job_title, description, skills, exclude or [], n) or []:
        if _norm(q) not in seen and len(out) < n:
            seen.add(_norm(q)); out.append(q)
    if len(out) < n:  # offline, or the model returned too few: top up from the built-in bank
        for q in _fallback_questions(job_title, skills, seen, n - len(out), seed):
            seen.add(_norm(q)); out.append(q)
    return out[:n]


def _rubric(question: str, answer: str, skills: list[str]) -> dict:
    words = re.findall(r"\w+", answer.lower())
    n = len(words)
    kw_hits = [s for s in skills if s.lower() in answer.lower()]
    structure = sum(1 for w in ("because", "therefore", "first", "then", "finally", "trade-off", "tradeoff", "however", "example") if w in words)
    technical = min(10, 3 + len(kw_hits) * 2 + (2 if n > 60 else 0) + (1 if re.search(r"\d", answer) else 0))
    communication = min(10, 2 + (4 if 40 <= n <= 220 else 2 if n >= 20 else 0) + min(structure, 4))
    problem = min(10, 2 + structure * 2 + (2 if n > 50 else 0))
    if n < 8:
        technical, communication, problem = min(technical, 2), min(communication, 2), min(problem, 2)
    notes = []
    notes.append("Good depth." if n > 60 else "Answer was brief; add detail and a concrete example.")
    if kw_hits:
        notes.append(f"Referenced relevant skills: {', '.join(kw_hits)}.")
    else:
        notes.append("Mention specific tools/technologies from the role.")
    if structure < 2:
        notes.append("Structure your answer (context → approach → result).")
    return {"technical": technical, "communication": communication, "problem_solving": problem, "feedback": " ".join(notes), "engine": "rubric"}


def evaluate_answer(question: str, answer: str, skills: list[str]) -> dict:
    if not settings.anthropic_api_key:
        return _rubric(question, answer, skills)
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        msg = client.messages.create(
            model="claude-sonnet-5-5", max_tokens=400,
            messages=[{"role": "user", "content":
                       "You are a fair technical interviewer. Score the answer 0-10 for technical accuracy, communication "
                       "and problem solving. Reply ONLY with JSON: {\"technical\":int,\"communication\":int,"
                       "\"problem_solving\":int,\"feedback\":str}.\n\nQuestion: " + question + "\n\nAnswer: " + answer[:4000]}],
        )
        data = json.loads(re.search(r"\{.*\}", msg.content[0].text, re.S).group(0))
        data["engine"] = "llm"
        return data
    except Exception:
        return _rubric(question, answer, skills)


def build_report(transcript: list[dict]) -> dict:
    if not transcript:
        return {"overall": 0, "recommendation": "insufficient_data", "summary": "No answers submitted."}
    avg = lambda k: round(sum(t["scores"][k] for t in transcript) / len(transcript), 1)
    tech, comm, prob = avg("technical"), avg("communication"), avg("problem_solving")
    overall = round((tech * 0.5 + comm * 0.2 + prob * 0.3) * 10)
    rec = "strong" if overall >= 75 else "moderate" if overall >= 55 else "weak"
    return {
        "overall": overall, "technical": tech, "communication": comm, "problem_solving": prob,
        "recommendation": rec,
        "summary": f"Technical {tech}/10, communication {comm}/10, problem solving {prob}/10. "
                   "This is an advisory report: a recruiter must review it before any hiring decision.",
        "requires_recruiter_review": True,
    }


def generate_program_spec(difficulty: str, avoid: list[str]) -> tuple | None:
    """Ask Claude for a NEW stdin/stdout programming problem. Returns (difficulty, prompt, python_solution, inputs) or None.
    The expected outputs are computed by running the reference solution, so a wrong AI answer key cannot reach candidates."""
    if not settings.anthropic_api_key:
        return None
    try:
        import anthropic

        msg = anthropic.Anthropic(api_key=settings.anthropic_api_key).messages.create(
            model="claude-sonnet-5-5", max_tokens=1200,
            messages=[{"role": "user", "content":
                       f"Write ONE new {difficulty} programming problem solvable in any language by reading standard input and printing standard output. "
                       "It must be different from these existing problems:\n- " + "\n- ".join(a[:90] for a in avoid) +
                       '\nReply ONLY with JSON: {"prompt": str (state the exact input and output format), "solution": str (Python 3 program reading stdin), '
                       '"inputs": [5 to 7 distinct stdin strings including edge cases]}.'}])
        data = json.loads(re.search(r"\{.*\}", msg.content[0].text, re.S).group(0))
        prompt, solution, inputs = str(data["prompt"]).strip(), str(data["solution"]), [str(i) for i in data["inputs"]]
        if not (20 <= len(prompt) <= 1500 and len(solution) <= 3000 and 4 <= len(inputs) <= 8):
            return None
        return (difficulty, prompt, solution, inputs)
    except Exception:
        return None

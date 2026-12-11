"""Transparent, explainable ATS scoring.

The score is a weighted sum of three components, each shown to the candidate and
recruiter. It is advisory only: nothing in this module rejects a candidate.
"""
from .resume_parser import education_level, find_skills

WEIGHTS = {"skills": 0.6, "experience": 0.25, "education": 0.15}


def _edu_required(job_text: str) -> int:
    lvl = education_level(job_text)
    return lvl if lvl else 2  # assume a bachelor's degree if unspecified


def score_resume(resume_parsed: dict, job_title: str, job_description: str,
                 job_skills: list[str], min_experience_years: float) -> dict:
    required = sorted(set(job_skills) | set(find_skills(job_description)))
    have = set(resume_parsed.get("skills", []))
    matching = [s for s in required if s in have]
    missing = [s for s in required if s not in have]

    skills_pct = round(100 * len(matching) / len(required)) if required else 100

    years = resume_parsed.get("years_experience", 0.0)
    if min_experience_years <= 0:
        exp_pct = 100
    else:
        exp_pct = round(min(1.0, years / min_experience_years) * 100)

    need = _edu_required(job_description)
    got = resume_parsed.get("education_level", 0)
    edu_pct = 100 if got >= need else (60 if got == need - 1 and got > 0 else 30 if got else 0)

    overall = round(
        skills_pct * WEIGHTS["skills"] + exp_pct * WEIGHTS["experience"] + edu_pct * WEIGHTS["education"]
    )

    explanation = [
        f"Skills ({int(WEIGHTS['skills']*100)}% weight): {len(matching)} of {len(required)} required skills found.",
        f"Experience ({int(WEIGHTS['experience']*100)}% weight): about {years:g} years detected vs {min_experience_years:g} requested.",
        f"Education ({int(WEIGHTS['education']*100)}% weight): detected level {got} vs expected level {need}.",
        "This score is advisory. A recruiter reviews every application; no candidate is auto-rejected.",
    ]
    if overall >= 75:
        verdict = "Strong match"
    elif overall >= 50:
        verdict = "Partial match"
    else:
        verdict = "Low match"

    return {
        "overall": overall,
        "skills_match": skills_pct,
        "experience_match": exp_pct,
        "education_match": edu_pct,
        "matching_skills": matching,
        "missing_skills": missing,
        "verdict": verdict,
        "explanation": explanation,
        "weights": WEIGHTS,
    }


def check_eligibility(resume_parsed: dict, min_experience_years: float) -> tuple[bool, list[str]]:
    """Basic eligibility only (resume has readable content). Never a quality gate."""
    problems = []
    if resume_parsed.get("word_count", 0) < 30:
        problems.append("Resume appears to contain very little readable text.")
    return (not problems, problems)

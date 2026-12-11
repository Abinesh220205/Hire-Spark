"""Embedding-based job recommendations.

Deterministic hashed bag-of-words embeddings (word + bigram features, sublinear TF, L2-normalised) need no
model download and run offline. `embed()` is the single swap point: replace it with a sentence-transformer or an
API embedding model and the rest of the pipeline (cosine similarity + skill overlap blend) is unchanged.
"""
import hashlib
import math
import re

DIM = 512
STOP = set("a an the and or of to in for with on at by is are be as from this that you we our your will it its".split())


def _tokens(text: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9+#.]{2,}", text.lower()) if w not in STOP]
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def embed(text: str) -> list[float]:
    vec = [0.0] * DIM
    counts: dict[str, int] = {}
    for t in _tokens(text):
        counts[t] = counts.get(t, 0) + 1
    for tok, c in counts.items():
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % DIM] += (1 if (h >> 100) & 1 else -1) * (1 + math.log(c))
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def rank_jobs(profile_text: str, user_skills: set[str], jobs: list[dict]) -> list[tuple[float, dict]]:
    """jobs: [{"text": str, "skills": set[str], ...}] -> sorted [(score 0..1, job)]."""
    pv = embed(profile_text)
    out = []
    for j in jobs:
        sem = max(0.0, cosine(pv, embed(j["text"])))
        sem = min(1.0, sem * 2.5)  # sparse text overlap is naturally small; rescale
        overlap = len(j["skills"] & user_skills) / len(j["skills"]) if j["skills"] else 0.0
        out.append((round(0.6 * overlap + 0.4 * sem, 4), j))
    out.sort(key=lambda x: x[0], reverse=True)
    return out

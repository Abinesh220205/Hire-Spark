"""Question bank: aptitude generators + technical bank.

Aptitude questions are produced by parameterised generators (so the bank can always be
topped up with fresh, correct questions) plus static logical/verbal items. Every question
is stored in the DB and the per-user `seen_questions` table prevents repeats.
"""
import math
import random

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import question_bank_extra as extra
from . import question_bank_programs as progs
from ..models import Question, SeenQuestion

Q = tuple[str, list[str], int, str]  # prompt, options, correct_index, explanation


def _opts(correct: int | float, rng: random.Random, fmt=str) -> tuple[list[str], int]:
    vals = {correct}
    step = max(1, abs(int(correct)) // 8 or 1)
    tries = 0
    while len(vals) < 4 and tries < 50:
        tries += 1
        cand = correct + rng.choice([-3, -2, -1, 1, 2, 3, 4]) * step
        if cand > 0 or correct <= 0:
            vals.add(cand)
    lst = list(vals)
    rng.shuffle(lst)
    return [fmt(v) for v in lst], lst.index(correct)


# ---------------- quantitative ----------------
def q_percent(r: random.Random) -> Q:
    p, n = r.choice([5, 10, 15, 20, 25, 30, 40, 50, 60, 75]), r.randrange(40, 2001, 20)
    ans = p * n // 100
    o, i = _opts(ans, r)
    return f"What is {p}% of {n}?", o, i, f"{p}/100 × {n} = {ans}."


def q_simple_interest(r: random.Random) -> Q:
    P, R, T = r.randrange(1000, 20001, 1000), r.choice([5, 6, 8, 10, 12]), r.choice([2, 3, 4, 5])
    ans = P * R * T // 100
    o, i = _opts(ans, r)
    return (f"Find the simple interest on ₹{P} at {R}% per annum for {T} years.", o, i,
            f"SI = P×R×T/100 = {P}×{R}×{T}/100 = {ans}.")


def q_compound_interest(r: random.Random) -> Q:
    P, R = r.randrange(1000, 10001, 500), r.choice([10, 20])
    ans = round(P * ((1 + R / 100) ** 2 - 1))
    o, i = _opts(ans, r)
    return (f"What is the compound interest on ₹{P} at {R}% per annum for 2 years (compounded yearly)?", o, i,
            f"A = P(1+R/100)² = {P}×{(1+R/100)**2:.2f} → CI = {ans}.")


def q_average_missing(r: random.Random) -> Q:
    nums = [r.randrange(10, 60) for _ in range(4)]
    avg = r.randrange(max(nums) // 2 + 10, 70)
    fifth = 5 * avg - sum(nums)
    if fifth <= 0:
        return q_average_missing(r)
    o, i = _opts(fifth, r)
    return (f"The average of five numbers is {avg}. Four of them are {', '.join(map(str, nums))}. What is the fifth?", o, i,
            f"Total = 5×{avg} = {5*avg}; fifth = {5*avg} − {sum(nums)} = {fifth}.")


def q_train_speed(r: random.Random) -> Q:
    kmh, t = r.choice([36, 54, 72, 90, 108]), r.choice([5, 10, 12, 15])
    length = (kmh * 5 // 18) * t
    o, i = _opts(kmh, r)
    return (f"A train {length} m long crosses a pole in {t} seconds. What is its speed in km/h?", o, i,
            f"Speed = {length}/{t} = {length//t} m/s × 18/5 = {kmh} km/h.")


def q_profit(r: random.Random) -> Q:
    cp, p = r.randrange(100, 2001, 20), r.choice([5, 10, 15, 20, 25, 30])
    sp = cp * (100 + p) // 100
    o, i = _opts(sp, r)
    return (f"An article bought for ₹{cp} is sold at a profit of {p}%. What is the selling price (₹)?", o, i,
            f"SP = {cp} × (100+{p})/100 = {sp}.")


def q_work(r: random.Random) -> Q:
    a, b = r.choice([(10, 15), (12, 24), (20, 30), (15, 30), (6, 12), (30, 60), (18, 9), (12, 6),
                     (20, 5), (40, 10), (36, 18), (45, 90), (24, 8), (28, 14)])
    ans = a * b // (a + b)
    o, i = _opts(ans, r)
    return (f"A can finish a job in {a} days and B in {b} days. Working together, in how many days will they finish it?", o, i,
            f"Together = ab/(a+b) = {a}×{b}/{a+b} = {ans} days.")


def q_ratio(r: random.Random) -> Q:
    a, b = r.choice([(2, 3), (3, 5), (4, 5), (1, 4), (3, 7), (2, 5)])
    N = (a + b) * r.randrange(5, 40)
    ans = N * a // (a + b)
    o, i = _opts(ans, r)
    return (f"₹{N} is divided between two people in the ratio {a}:{b}. What is the first person's share (₹)?", o, i,
            f"Share = {N}×{a}/{a+b} = {ans}.")


def q_hcf(r: random.Random) -> Q:
    g = r.choice([2, 3, 4, 5, 6, 7, 8, 9])
    m, n = r.choice([(2, 3), (3, 5), (4, 5), (5, 7), (2, 5), (3, 4), (5, 6), (7, 8)])
    x, y = g * m, g * n
    ans = math.gcd(x, y)
    o, i = _opts(ans, r)
    return f"Find the HCF of {x} and {y}.", o, i, f"Both are multiples of {g}; the common factor {m} and {n} are coprime, so HCF = {g}."


def q_lcm(r: random.Random) -> Q:
    x, y = r.choice([(4, 6), (6, 8), (8, 12), (9, 12), (10, 15), (12, 18), (14, 21), (15, 20), (16, 24), (18, 24)])
    ans = x * y // math.gcd(x, y)
    o, i = _opts(ans, r)
    return f"Find the LCM of {x} and {y}.", o, i, f"LCM = {x}×{y}/HCF({x},{y}) = {ans}."


def q_equation(r: random.Random) -> Q:
    x, a, c = r.randrange(2, 30), r.randrange(2, 9), r.randrange(1, 40)
    b = a * x + c
    o, i = _opts(x, r)
    return f"If {a}x + {c} = {b}, what is x?", o, i, f"{a}x = {b} − {c} = {a*x}, so x = {x}."


def q_area(r: random.Random) -> Q:
    L, B = r.randrange(5, 40), r.randrange(3, 30)
    ans = L * B
    o, i = _opts(ans, r)
    return f"The length and breadth of a rectangle are {L} cm and {B} cm. What is its area (cm²)?", o, i, f"{L}×{B} = {ans}."


QUANT = [q_percent, q_simple_interest, q_compound_interest, q_average_missing, q_train_speed, q_profit,
         q_work, q_ratio, q_hcf, q_lcm, q_equation, q_area]


# ---------------- logical ----------------
def l_arith(r: random.Random) -> Q:
    a, d = r.randrange(1, 30), r.randrange(2, 12)
    s = [a + d * k for k in range(5)]
    ans = a + d * 5
    o, i = _opts(ans, r)
    return f"Find the next number: {', '.join(map(str, s))}, ?", o, i, f"Common difference {d}; next = {s[-1]} + {d} = {ans}."


def l_geo(r: random.Random) -> Q:
    a, m = r.randrange(1, 6), r.choice([2, 3])
    s = [a * m ** k for k in range(4)]
    ans = a * m ** 4
    o, i = _opts(ans, r)
    return f"Find the next number: {', '.join(map(str, s))}, ?", o, i, f"Each term is multiplied by {m}; next = {ans}."


def l_growing_diff(r: random.Random) -> Q:
    a, d = r.randrange(1, 15), r.randrange(1, 4)
    s, cur, step = [a], a, d
    for _ in range(4):
        cur += step
        s.append(cur)
        step += 1
    ans = s[-1] + step
    o, i = _opts(ans, r)
    return (f"Find the next number: {', '.join(map(str, s))}, ?", o, i,
            f"Differences grow by 1 each time ({d}, {d+1}, {d+2}, …); next difference is {step}, so {s[-1]}+{step} = {ans}.")


WORDS = ["CODE", "DATA", "JAVA", "TEAM", "SKILL", "CLOUD", "STACK", "QUERY", "LOGIC", "ARRAY", "TOKEN", "ROUTE"]


def _shift(w: str, k: int) -> str:
    return "".join(chr((ord(c) - 65 + k) % 26 + 65) for c in w)


def l_coding(r: random.Random) -> Q:
    k, w = r.choice([1, 2, 3]), r.choice(WORDS)
    ex = "".join(r.sample("BDFGHKLMNPQ", 3))
    correct = _shift(w, k)
    opts = list({correct, _shift(w, k + 1), _shift(w, k - 1) if k > 1 else _shift(w, k + 2), _shift(w, -k)})
    while len(opts) < 4:
        opts.append(_shift(w, r.randrange(4, 9)))
        opts = list(dict.fromkeys(opts))
    r.shuffle(opts)
    return (f"In a certain code, each letter is replaced by the letter {k} place(s) ahead in the alphabet "
            f"(e.g. {ex[0]} → {_shift(ex[0], k)}). How is {w} written in this code?", opts, opts.index(correct),
            f"Shift every letter of {w} forward by {k}: {correct}.")


def l_direction(r: random.Random) -> Q:
    n, m = r.randrange(10, 60, 5), r.randrange(10, 60, 5)
    o, i = _opts(m, r)
    return (f"A man walks {n} m north, turns right and walks {m} m, then turns right again and walks {n} m. "
            f"How far is he from the starting point (m)?", o, i,
            f"The north and south legs cancel, leaving only the {m} m east leg.")


def l_rank(r: random.Random) -> Q:
    n = r.randrange(25, 60)
    k = r.randrange(5, n - 5)
    ans = n - k + 1
    o, i = _opts(ans, r)
    return (f"In a row of {n} students, Asha is {k}th from the left. What is her position from the right?", o, i,
            f"Position from right = {n} − {k} + 1 = {ans}.")


LOGICAL_GEN = [l_arith, l_geo, l_growing_diff, l_coding, l_direction, l_rank]

LOGICAL_STATIC: list[Q] = [
    ("Pointing to a photo, Ravi says: 'He is the son of my father's only son.' Who is in the photo?",
     ["Ravi's brother", "Ravi's son", "Ravi himself", "Ravi's nephew"], 1, "Father's only son is Ravi; so the man is Ravi's son."),
    ("Which one is the odd one out? Python, Java, HTML, C++", ["Python", "Java", "HTML", "C++"], 2,
     "HTML is a markup language; the others are programming languages."),
    ("Which one is the odd one out? 16, 25, 36, 48", ["16", "25", "36", "48"], 3, "16, 25, 36 are perfect squares; 48 is not."),
    ("All engineers are logical. Some logical people are artists. Which conclusion is certain?",
     ["All engineers are artists", "Some engineers are artists", "All engineers are logical", "No artist is an engineer"], 2,
     "Only 'All engineers are logical' is stated directly."),
    ("If all roses are flowers and some flowers fade quickly, which is definitely true?",
     ["All roses fade quickly", "Some roses fade quickly", "All roses are flowers", "No rose fades quickly"], 2,
     "Only the first premise is guaranteed."),
    ("If MONDAY is coded as 1, TUESDAY as 2 and so on through the week, what is the code for FRIDAY?",
     ["4", "5", "6", "7"], 1, "Mon=1, Tue=2, Wed=3, Thu=4, Fri=5."),
    ("A is the mother of B. B is the sister of C. C is the son of D. How is A related to D?",
     ["Wife", "Sister", "Mother-in-law", "Daughter"], 0, "A is C's mother and D is C's father, so A is D's wife."),
    ("Which number should replace the question mark? 3, 6, 12, 24, ?", ["30", "36", "48", "42"], 2, "Each term doubles."),
    ("Today is Wednesday. What day will it be after 59 days?", ["Friday", "Thursday", "Saturday", "Sunday"], 0,
     "59 mod 7 = 3, so Wednesday + 3 = Saturday."),
    ("Find the odd one out: Stack, Queue, Array, Compiler", ["Stack", "Queue", "Array", "Compiler"], 3,
     "Compiler is a tool; the others are data structures."),
]
# the weekday question above was mis-keyed during drafting; correct it explicitly
LOGICAL_STATIC[8] = ("Today is Wednesday. What day will it be after 59 days?",
                     ["Friday", "Thursday", "Saturday", "Sunday"], 2, "59 mod 7 = 3, so Wednesday + 3 = Saturday.")


# ---------------- verbal ----------------
SYNONYMS = {
    "Abundant": "Plentiful", "Brief": "Short", "Candid": "Frank", "Diligent": "Hardworking", "Eloquent": "Fluent",
    "Frugal": "Thrifty", "Genuine": "Authentic", "Hostile": "Unfriendly", "Inevitable": "Unavoidable",
    "Keen": "Eager", "Lucid": "Clear", "Meticulous": "Careful", "Obsolete": "Outdated", "Prudent": "Wise",
    "Resilient": "Flexible", "Scarce": "Rare", "Tedious": "Boring", "Vivid": "Bright", "Zealous": "Passionate",
    "Benevolent": "Kind", "Coherent": "Logical", "Ambiguous": "Unclear", "Pragmatic": "Practical", "Verbose": "Wordy",
}
ANTONYMS = {
    "Ancient": "Modern", "Expand": "Contract", "Victory": "Defeat", "Generous": "Stingy", "Transparent": "Opaque",
    "Optimistic": "Pessimistic", "Accept": "Reject", "Rigid": "Flexible", "Scarce": "Abundant", "Humble": "Arrogant",
    "Increase": "Decrease", "Permanent": "Temporary", "Strengthen": "Weaken", "Cautious": "Reckless", "Complex": "Simple",
    "Ascend": "Descend", "Praise": "Criticize", "Failure": "Success",
}


def _word_q(r: random.Random, word: str, answer: str, pool: dict, kind: str) -> Q:
    others = [v for v in pool.values() if v != answer]
    opts = r.sample(others, 3) + [answer]
    r.shuffle(opts)
    label = "closest in meaning to" if kind == "syn" else "opposite in meaning to"
    return f"Choose the word {label} '{word}'.", opts, opts.index(answer), f"'{word}' ↔ '{answer}'."


def verbal_gen(r: random.Random) -> Q:
    if r.random() < 0.55:
        w, a = r.choice(list(SYNONYMS.items()))
        return _word_q(r, w, a, SYNONYMS, "syn")
    w, a = r.choice(list(ANTONYMS.items()))
    return _word_q(r, w, a, ANTONYMS, "ant")


VERBAL_STATIC: list[Q] = [
    ("Choose the correct sentence.", ["She don't like coffee.", "She doesn't likes coffee.", "She doesn't like coffee.", "She not like coffee."], 2,
     "Third-person singular negative uses 'doesn't' + base verb."),
    ("Fill in the blank: He has been working here ___ 2019.", ["for", "since", "from", "during"], 1, "'Since' marks a starting point in time."),
    ("Fill in the blank: Neither of the candidates ___ prepared.", ["were", "are", "was", "have"], 2, "'Neither' takes a singular verb."),
    ("Identify the error: 'The team are playing well, and so is their captain.'", ["The team are", "playing well", "and so is", "No error"], 3,
     "In British usage 'team are' is acceptable; the sentence has no error."),
    ("Fill in the blank: She is good ___ mathematics.", ["in", "at", "on", "for"], 1, "'Good at' is the correct collocation."),
    ("One word for 'a person who speaks many languages':", ["Polyglot", "Linguist", "Orator", "Translator"], 0, "A polyglot speaks several languages."),
    ("Choose the correctly spelt word.", ["Accomodation", "Accommodation", "Acommodation", "Acomodation"], 1, "Accommodation has double c and double m."),
    ("Fill in the blank: If I ___ you, I would apply immediately.", ["am", "was", "were", "be"], 2, "Subjunctive mood uses 'were'."),
    ("Choose the passive form of: 'The manager approved the leave.'", ["The leave approved the manager.", "The leave was approved by the manager.",
     "The leave is approving by the manager.", "The manager was approved by the leave."], 1, "Object becomes subject + was + past participle."),
    ("Idiom: 'To burn the midnight oil' means", ["To waste resources", "To work late into the night", "To start a fire", "To sleep early"], 1,
     "It means working or studying late at night."),
]


# ---------------- technical bank ----------------
# Role-specific MCQs (one per difficulty per role). correct_index points into options.
def _mcq(role, diff, prompt, options, correct, explanation, category="concepts"):
    return dict(kind="technical", category=category, role_track=role, difficulty=diff, qtype="mcq", prompt=prompt,
                options=options, correct_index=correct, explanation=explanation)


ROLE_MCQ = [
    _mcq("Python Developer", "easy", "What is the output of len({1, 2, 2, 3})?", ["4", "3", "2", "Error"], 1, "Sets drop duplicates, leaving {1,2,3}."),
    _mcq("Python Developer", "medium", "Which statement about Python's GIL is correct?", ["It lets threads run bytecode in parallel on many cores",
         "Only one thread executes Python bytecode at a time in CPython", "It only affects async code", "It was removed in Python 2"], 1,
         "CPython's GIL serialises bytecode execution, so CPU-bound threads don't scale."),
    _mcq("Python Developer", "hard", "What does `def f(x, acc=[]): acc.append(x); return acc` return for f(1) then f(2)?", ["[1] then [2]", "[1] then [1, 2]", "[1, 2] both times", "Error"], 1,
         "The mutable default is created once and shared between calls."),
    _mcq("Backend Developer", "easy", "Which HTTP status code means 'resource created'?", ["200", "201", "204", "302"], 1, "201 Created."),
    _mcq("Backend Developer", "medium", "What is the main purpose of a database index?", ["Encrypt rows", "Speed up reads on indexed columns", "Reduce disk usage", "Enforce foreign keys"], 1,
         "Indexes trade write cost and space for faster lookups."),
    _mcq("Backend Developer", "hard", "Two requests update the same row concurrently and one update is silently lost. Which fix is correct?",
         ["Add more RAM", "Use optimistic locking or SELECT … FOR UPDATE", "Disable transactions", "Retry the read"], 1,
         "Row locking or version checks prevent lost updates."),
    _mcq("Java Developer", "easy", "Which keyword prevents a Java class from being subclassed?", ["static", "final", "private", "abstract"], 1, "A final class cannot be extended."),
    _mcq("Java Developer", "medium", "What is the difference between == and .equals() for Strings in Java?", ["No difference", "== compares references; equals compares content",
         "== compares content; equals compares references", "equals is only for numbers"], 1, "== checks identity, equals() checks value."),
    _mcq("Java Developer", "hard", "Which collection gives O(1) average lookup but no ordering guarantee?", ["TreeMap", "LinkedList", "HashMap", "ArrayDeque"], 2,
         "HashMap uses hashing for O(1) average get/put."),
    _mcq("Full Stack Developer", "easy", "Which HTML tag is semantic for the main navigation links?", ["<div>", "<nav>", "<span>", "<section>"], 1, "<nav> is the semantic navigation landmark."),
    _mcq("Full Stack Developer", "medium", "In React, why must list items have a stable `key`?", ["For CSS styling", "So React can match elements between renders",
         "To enable SSR", "To sort the list"], 1, "Keys let React reconcile list items efficiently and correctly."),
    _mcq("Full Stack Developer", "hard", "A browser blocks your API call with a CORS error. What actually fixes it?", ["Disable HTTPS", "Return proper Access-Control-Allow-Origin headers from the server",
         "Switch to GET", "Clear cookies"], 1, "CORS is enforced by browsers and configured on the server."),
    _mcq("Data Analyst", "easy", "Which SQL clause filters rows AFTER aggregation?", ["WHERE", "HAVING", "ORDER BY", "LIMIT"], 1, "HAVING filters groups; WHERE filters rows before grouping."),
    _mcq("Data Analyst", "medium", "A column has 5% missing values, normally distributed. A common safe imputation is:", ["Delete the column", "Fill with the mean/median", "Fill with 0 always", "Ignore silently"], 1,
         "Mean/median imputation is a standard baseline for low missingness."),
    _mcq("Data Analyst", "hard", "Your A/B test shows p = 0.03 across 20 simultaneous metrics. The best interpretation is:", ["Definitely significant", "Possibly a false positive; adjust for multiple comparisons",
         "Increase the sample to 1", "p-values are meaningless"], 1, "With many comparisons, some small p-values appear by chance."),
    _mcq("AI/ML Engineer", "easy", "Which problem is a classification task?", ["Predicting house price", "Predicting if an email is spam", "Forecasting temperature", "Estimating salary"], 1,
         "Classification predicts discrete labels."),
    _mcq("AI/ML Engineer", "medium", "Training accuracy is 99% but validation accuracy is 70%. This most likely indicates:", ["Underfitting", "Overfitting", "Perfect model", "Data leakage fixed"], 1,
         "A large train/validation gap signals overfitting."),
    _mcq("AI/ML Engineer", "hard", "Why is accuracy a poor metric for a dataset with 99% negatives?", ["It is slow", "A model predicting all negatives scores 99%",
         "It needs GPUs", "It ignores labels"], 1, "Use precision/recall/F1 or PR-AUC on imbalanced data."),
    _mcq("Software Engineer", "easy", "What is the time complexity of binary search on a sorted array?", ["O(n)", "O(log n)", "O(n log n)", "O(1)"], 1, "Each step halves the search space."),
    _mcq("Software Engineer", "medium", "Which data structure is best for implementing 'undo'?", ["Queue", "Stack", "Heap", "Graph"], 1, "LIFO behaviour matches undo."),
    _mcq("Software Engineer", "hard", "Which statement about deadlock is true?", ["It needs only one thread", "It can occur when threads hold locks while waiting for each other",
         "It is caused by recursion", "It only occurs in single-core CPUs"], 1, "Circular wait over held locks causes deadlock."),
]


def _code(diff, category, prompt, fn, starter, cases, explanation, qtype="coding"):
    return dict(kind="technical", category=category, role_track=None, difficulty=diff, qtype=qtype, prompt=prompt,
                function_name=fn, starter_code=starter, test_cases=[{"args": a, "expected": e} for a, e in cases],
                explanation=explanation)


GENERIC_CODING = [
    # ---- easy
    _code("easy", "coding", "Write `sum_even(nums)` returning the sum of the even numbers in a list.", "sum_even",
          "def sum_even(nums):\n    pass\n", [([[1, 2, 3, 4]], 6), ([[]], 0), ([[7, 9]], 0), ([[2, 2, 2]], 6)], "Filter n % 2 == 0 and sum."),
    _code("easy", "coding", "Write `is_palindrome(s)` that returns True if the string reads the same forwards and backwards (ignore case).", "is_palindrome",
          "def is_palindrome(s):\n    pass\n", [(["Madam"], True), (["hello"], False), (([""]), True), (["Aa"], True)], "Compare lowercase s with its reverse."),
    _code("easy", "coding", "Write `count_vowels(s)` returning the number of vowels (a, e, i, o, u, any case).", "count_vowels",
          "def count_vowels(s):\n    pass\n", [(["Hello"], 2), (["xyz"], 0), (["AEIOU"], 5), ([""], 0)], "Count characters in 'aeiou' after lowercasing."),
    _code("easy", "coding", "Write `fizzbuzz(n)` returning a list of strings for 1..n: 'Fizz' for multiples of 3, 'Buzz' for 5, 'FizzBuzz' for both, else the number as a string.",
          "fizzbuzz", "def fizzbuzz(n):\n    pass\n", [([5], ["1", "2", "Fizz", "4", "Buzz"]), ([15], None), ([1], ["1"])],
          "Check 15 first, then 3 and 5."),
    _code("easy", "coding", "Write `max_diff(nums)` returning the difference between the largest and smallest values (0 for an empty list).", "max_diff",
          "def max_diff(nums):\n    pass\n", [([[3, 9, 1]], 8), ([[]], 0), ([[5]], 0)], "max(nums) - min(nums) with an empty guard."),
    # ---- medium
    _code("medium", "coding", "Write `two_sum(nums, target)` returning the indices [i, j] (i < j) of the two numbers adding to target. Exactly one solution exists.",
          "two_sum", "def two_sum(nums, target):\n    pass\n", [([[2, 7, 11, 15], 9], [0, 1]), ([[3, 2, 4], 6], [1, 2]), ([[3, 3], 6], [0, 1])],
          "Use a dict of value → index for O(n)."),
    _code("medium", "coding", "Write `valid_parentheses(s)` returning True if every (), [] and {} is correctly opened and closed.", "valid_parentheses",
          "def valid_parentheses(s):\n    pass\n", [(["()[]{}"], True), (["(]"], False), (["([{}])"], True), (["(("], False), ([""], True)], "Use a stack."),
    _code("medium", "coding", "Write `first_unique_char(s)` returning the first non-repeating character, or '' if none.", "first_unique_char",
          "def first_unique_char(s):\n    pass\n", [(["leetcode"], "l"), (["aabb"], ""), (["abcabcd"], "d")], "Count with a dict, then scan."),
    _code("medium", "coding", "Write `merge_intervals(intervals)` that merges overlapping [start, end] intervals and returns them sorted.", "merge_intervals",
          "def merge_intervals(intervals):\n    pass\n", [([[[1, 3], [2, 6], [8, 10]]], [[1, 6], [8, 10]]), ([[[1, 4], [4, 5]]], [[1, 5]]), ([[]], [])],
          "Sort by start, then extend the last interval when overlapping."),
    # ---- hard
    _code("hard", "coding", "Write `longest_unique_substring(s)` returning the length of the longest substring without repeating characters.", "longest_unique_substring",
          "def longest_unique_substring(s):\n    pass\n", [(["abcabcbb"], 3), (["bbbbb"], 1), (["pwwkew"], 3), ([""], 0), (["dvdf"], 3)], "Sliding window with last-seen index."),
    _code("hard", "coding", "Write `min_coins(coins, amount)` returning the fewest coins needed to make `amount`, or -1 if impossible.", "min_coins",
          "def min_coins(coins, amount):\n    pass\n", [([[1, 2, 5], 11], 3), ([[2], 3], -1), ([[1], 0], 0), ([[186, 419, 83, 408], 6249], 20)], "Bottom-up dynamic programming."),
    _code("hard", "coding", "Write `top_k_frequent(nums, k)` returning the k most frequent values sorted by frequency descending, ties broken by smaller value first.", "top_k_frequent",
          "def top_k_frequent(nums, k):\n    pass\n", [([[1, 1, 1, 2, 2, 3], 2], [1, 2]), ([[4, 4, 5, 5, 6], 2], [4, 5]), ([[1], 1], [1])], "Counter + sort by (-count, value)."),
]
# fix fizzbuzz 15 expected value explicitly
GENERIC_CODING[3]["test_cases"][1]["expected"] = ["1", "2", "Fizz", "4", "Buzz", "Fizz", "7", "8", "Fizz", "Buzz", "11", "Fizz", "13", "14", "FizzBuzz"]

GENERIC_DEBUG = [
    _code("easy", "debug", "This function should return the average of a list but crashes or is wrong. Fix it.\n\n"
          "def average(nums):\n    total = 0\n    for n in nums:\n        total += n\n    return total / len(nums) + 1", "average",
          "def average(nums):\n    total = 0\n    for n in nums:\n        total += n\n    return total / len(nums) + 1\n",
          [([[2, 4, 6]], 4), ([[10]], 10), ([[1, 2]], 1.5)], "Remove the stray '+ 1'.", qtype="debug"),
    _code("medium", "debug", "`dedupe` should remove duplicates while keeping first-seen order. Fix it.\n\n"
          "def dedupe(items):\n    return list(set(items))", "dedupe", "def dedupe(items):\n    return list(set(items))\n",
          [([[3, 1, 3, 2, 1]], [3, 1, 2]), ([[]], []), ([["a", "b", "a"]], ["a", "b"])], "Sets lose order; track seen items in a list/dict.", qtype="debug"),
    _code("hard", "debug", "`flatten` should flatten arbitrarily nested lists but misses deep nesting. Fix it.\n\n"
          "def flatten(xs):\n    out = []\n    for x in xs:\n        if isinstance(x, list):\n            out.extend(x)\n        else:\n            out.append(x)\n    return out", "flatten",
          "def flatten(xs):\n    out = []\n    for x in xs:\n        if isinstance(x, list):\n            out.extend(x)\n        else:\n            out.append(x)\n    return out\n",
          [([[1, [2, [3, [4]]]]], [1, 2, 3, 4]), ([[]], []), ([[[1], 2, [[3]]]], [1, 2, 3])], "Recurse into nested lists.", qtype="debug"),
]

SQL_SCHEMA = (
    "CREATE TABLE employees(id INTEGER, name TEXT, dept TEXT, salary INTEGER);"
    "INSERT INTO employees VALUES (1,'Asha','Eng',90000),(2,'Ravi','Eng',70000),(3,'Meena','HR',50000),"
    "(4,'Kiran','HR',60000),(5,'John','Sales',40000),(6,'Lina','Eng',90000),(7,'Omar','Sales',65000);"
)


def _sql(diff, prompt, expected, explanation):
    return dict(kind="technical", category="sql", role_track=None, difficulty=diff, qtype="sql", prompt=prompt,
                starter_code="-- write a single SELECT statement\n", explanation=explanation,
                test_cases=[{"schema": SQL_SCHEMA, "expected": expected}])


GENERIC_SQL = [
    _sql("easy", "Table employees(id, name, dept, salary). Write a query returning the names of employees earning more than 60000, ordered by name.",
         [["Asha"], ["Lina"], ["Omar"]], "SELECT name FROM employees WHERE salary > 60000 ORDER BY name;"),
    _sql("easy", "Return the number of employees in each dept as (dept, cnt), ordered by dept.", [["Eng", 3], ["HR", 2], ["Sales", 2]],
         "SELECT dept, COUNT(*) FROM employees GROUP BY dept ORDER BY dept;"),
    _sql("medium", "Return (dept, avg_salary) for departments whose average salary is above 60000, ordered by dept. Round nothing; compare using AVG(salary).",
         [["Eng", 83333.33333333333], ["Sales", 52500.0]][:1], "GROUP BY dept HAVING AVG(salary) > 60000."),
    _sql("medium", "Return the name of the highest paid employee in each dept as (dept, name), ordered by dept then name (include ties).",
         [["Eng", "Asha"], ["Eng", "Lina"], ["HR", "Kiran"], ["Sales", "Omar"]],
         "Join employees to MAX(salary) per dept."),
    _sql("hard", "Return the second highest DISTINCT salary as a single value column.", [[70000]],
         "SELECT MAX(salary) FROM employees WHERE salary < (SELECT MAX(salary) FROM employees);"),
    _sql("hard", "Return (name, dept, salary_rank) where salary_rank is the rank within the department by salary descending using DENSE_RANK, ordered by dept, salary_rank, name.",
         [["Asha", "Eng", 1], ["Lina", "Eng", 1], ["Ravi", "Eng", 2], ["Kiran", "HR", 1], ["Meena", "HR", 2], ["Omar", "Sales", 1], ["John", "Sales", 2]],
         "Window function: DENSE_RANK() OVER (PARTITION BY dept ORDER BY salary DESC)."),
]


def seed_question_bank(db: Session, aptitude_per_category: int = 45) -> int:
    """Idempotent: inserts missing questions (deduped on prompt)."""
    rng = random.Random(2026)
    existing = set(db.scalars(select(Question.prompt)).all())
    added = 0

    def add(**kw):
        nonlocal added
        if kw["prompt"] in existing:
            return
        existing.add(kw["prompt"])
        db.add(Question(**kw))
        added += 1

    def add_apt(category, item: Q):
        prompt, options, idx, expl = item
        add(kind="aptitude", category=category, difficulty="medium", qtype="mcq", prompt=prompt,
            options=options, correct_index=idx, explanation=expl, marks=1)

    for cat, gens in (("quant", QUANT), ("logical", LOGICAL_GEN)):
        made, guard = 0, 0
        while made < aptitude_per_category and guard < 4000:
            guard += 1
            item = rng.choice(gens)(rng)
            if item[0] not in existing:
                add_apt(cat, item)
                made += 1
    for item in LOGICAL_STATIC:
        add_apt("logical", item)
    made, guard = 0, 0
    while made < aptitude_per_category and guard < 4000:
        guard += 1
        item = verbal_gen(rng)
        if item[0] not in existing:
            add_apt("verbal", item)
            made += 1
    for item in VERBAL_STATIC:
        add_apt("verbal", item)

    for q in ROLE_MCQ:
        add(marks={"easy": 5, "medium": 10, "hard": 15}[q["difficulty"]], **q)
    for q in GENERIC_CODING + GENERIC_DEBUG + GENERIC_SQL:
        add(marks={"easy": 5, "medium": 10, "hard": 15}[q["difficulty"]], **q)
    # ---- fill in the blanks (aptitude): generated + static verbal
    def add_blank(category, item):
        prompt, accepted, expl = item
        add(kind="aptitude", category=category, difficulty="medium", qtype="blank", prompt=prompt, accepted=accepted,
            explanation=expl, marks=1)

    for cat, gens in (("quant", progs.QUANT_BLANK), ("logical", progs.LOGICAL_BLANK), ("verbal", progs.VERBAL_BLANK_GEN)):
        made, guard = 0, 0
        while made < 20 and guard < 600:
            guard += 1
            item = rng.choice(gens)(rng)
            if item[0] not in existing:
                add_blank(cat, item)
                made += 1
    for item in progs.VERBAL_BLANK_STATIC:
        add_blank("verbal", item)

    # ---- stdin/stdout programs (Python / Java / JavaScript / C / C++) and HTML/CSS; expected outputs come from reference solutions
    marks_by = {"easy": 5, "medium": 10, "hard": 15}
    for spec in progs.STATIC:
        if spec[1] not in existing:
            q = progs.build_program(*spec)
            add(marks=marks_by[q["difficulty"]], **q)
    for _ in range(40):  # a starter pool of parameterised variants; more are generated on demand
        spec = progs.generate_spec(rng)
        if spec[1] not in existing:
            q = progs.build_program(*spec)
            add(marks=marks_by[q["difficulty"]], **q)
    for q in progs.WEB:
        add(marks=marks_by[q["difficulty"]], **q)

    # ---- expanded bank (question_bank_extra)
    marks = {"easy": 5, "medium": 10, "hard": 15}
    for role, diff, prompt, opts, idx, expl in extra.MCQ:
        add(**_mcq(role, diff, prompt, opts, idx, expl), marks=marks[diff])
    for diff, prompt, fn, starter, cases, expl, lang, role in extra.CODING:
        item = _code(diff, "coding", prompt, fn, starter, cases, expl)
        item["language"], item["role_track"] = lang, role
        add(marks=marks[diff], **item)
    for diff, prompt, fn, starter, cases, expl in extra.DEBUG:
        add(marks=marks[diff], **_code(diff, "debug", prompt, fn, starter, cases, expl, qtype="debug"))
    for diff, prompt, expected, expl in extra.SQL:
        add(marks=marks[diff], **_sql(diff, prompt, expected, expl))
    db.commit()
    return added


# ---------------- selection ----------------
def _seen(db: Session, user_id: int) -> set[int]:
    return set(db.scalars(select(SeenQuestion.question_id).where(SeenQuestion.user_id == user_id)))


def mark_seen(db: Session, user_id: int, ids: list[int]) -> None:
    have = _seen(db, user_id)
    for qid in ids:
        if qid not in have:
            db.add(SeenQuestion(user_id=user_id, question_id=qid))


def _topup(db: Session, category: str, need: int, seen: set[int], qtype: str = "mcq") -> list[Question]:
    """Unseen aptitude questions for this candidate. If they run out, generate brand-new ones so repeats never happen."""
    pool = list(db.scalars(select(Question).where(Question.kind == "aptitude", Question.category == category, Question.qtype == qtype,
                                                  Question.job_id.is_(None), Question.id.notin_(seen or {0}))))
    if len(pool) >= need:
        return pool
    rng = random.Random()
    existing = set(db.scalars(select(Question.prompt)).all())
    if qtype == "blank":
        gens = {"quant": progs.QUANT_BLANK, "logical": progs.LOGICAL_BLANK, "verbal": progs.VERBAL_BLANK_GEN}[category]
    else:
        gens = {"quant": QUANT, "logical": LOGICAL_GEN}.get(category)
    guard = 0
    while len(pool) < need and guard < 3000:
        guard += 1
        item = rng.choice(gens)(rng) if gens else verbal_gen(rng)
        if item[0] in existing:
            continue
        existing.add(item[0])
        if qtype == "blank":
            q = Question(kind="aptitude", category=category, difficulty="medium", qtype="blank", prompt=item[0],
                         accepted=item[1], explanation=item[2], marks=1)
        else:
            q = Question(kind="aptitude", category=category, difficulty="medium", qtype="mcq", prompt=item[0],
                         options=item[1], correct_index=item[2], explanation=item[3], marks=1)
        db.add(q)
        db.flush()
        pool.append(q)
    return pool


def _make_programs(db: Session, difficulty: str, n: int) -> list[Question]:
    """Create n fresh programming problems (AI-written when ANTHROPIC_API_KEY is set, otherwise parameterised templates)."""
    from . import ai

    rng = random.Random()
    existing = set(db.scalars(select(Question.prompt)).all())
    marks = {"easy": 5, "medium": 10, "hard": 15}[difficulty]
    out: list[Question] = []
    guard = 0
    while len(out) < n and guard < 60:
        guard += 1
        spec = ai.generate_program_spec(difficulty, sorted(existing)[-30:]) or progs.generate_spec(rng, difficulty)
        if spec[1] in existing:
            continue
        existing.add(spec[1])
        try:
            fields = progs.build_program(*spec)
        except Exception:  # a bad AI-written reference solution must never break a candidate's test
            continue
        q = Question(marks=marks, **{**fields, "difficulty": difficulty})
        db.add(q)
        db.flush()
        out.append(q)
    return out


def pick_aptitude(db: Session, user_id: int, total: int = 30, job_id: int | None = None) -> list[Question]:
    """Recruiter-created aptitude questions for the job (if any) come first (max a third of the paper);
    the rest is filled evenly from the shared quant / logical / verbal bank."""
    seen = _seen(db, user_id)
    chosen: list[Question] = []
    if job_id:
        custom = list(db.scalars(select(Question).where(Question.job_id == job_id, Question.kind == "aptitude",
                                                        Question.id.notin_(seen or {0}))))
        random.shuffle(custom)
        chosen.extend(custom[: total // 3])
    remaining = total - len(chosen)
    blanks_each = 2 if remaining >= 15 else 0  # 6 fill-in-the-blank questions in a 30-question paper
    base, extra_n = divmod(remaining, 3)
    for i, cat in enumerate(("quant", "logical", "verbal")):
        per = base + (1 if i < extra_n else 0)
        n_blank = min(blanks_each, per)
        for qtype, n in (("blank", n_blank), ("mcq", per - n_blank)):
            if n:
                pool = _topup(db, cat, n, seen, qtype)
                chosen.extend(random.sample(pool, min(n, len(pool))))
    random.shuffle(chosen)
    return chosen


def pick_technical(db: Session, user_id: int, role_track: str, job_id: int | None = None) -> list[Question]:
    """2 easy + 2 medium + 2 hard (marks 5/10/15 each => 60). Recruiter-created questions for the job fill
    tier slots first; remaining slots are one role-specific MCQ + one hands-on problem from the shared bank."""
    seen = _seen(db, user_id)
    custom = list(db.scalars(select(Question).where(Question.job_id == job_id, Question.kind == "technical"))) if job_id else []
    chosen: list[Question] = []
    for diff in ("easy", "medium", "hard"):
        mine = [q for q in custom if q.difficulty == diff]
        fresh = [q for q in mine if q.id not in seen] or mine
        random.shuffle(fresh)
        tier: list[Question] = fresh[:2]
        if len(tier) < 2:
            base = [Question.kind == "technical", Question.difficulty == diff, Question.job_id.is_(None)]
            role_pool = list(db.scalars(select(Question).where(*base, Question.qtype == "mcq", Question.role_track == role_track,
                                                               Question.id.notin_(seen or {0}))))
            hands_on = list(db.scalars(select(Question).where(
                *base, Question.qtype != "mcq", or_(Question.role_track.is_(None), Question.role_track == role_track),
                Question.id.notin_(seen or {0}))))
            need_hands = 2 - len(tier) - (1 if role_pool else 0)
            if len(hands_on) < need_hands:  # unseen pool short: create brand-new problems instead of repeating
                hands_on.extend(_make_programs(db, diff, need_hands - len(hands_on)))
            if len(role_pool) + len(hands_on) < 2 - len(tier):  # still short (should not happen): allow repeats
                hands_on = list(db.scalars(select(Question).where(*base, Question.qtype != "mcq",
                                                                  or_(Question.role_track.is_(None), Question.role_track == role_track))))
            random.shuffle(role_pool)
            random.shuffle(hands_on)
            if role_pool and len(tier) < 2:
                tier.append(role_pool[0])
            tier.extend(hands_on[: 2 - len(tier)])
            if len(tier) < 2:
                tier.extend(role_pool[1: 1 + 2 - len(tier)])
        chosen.extend(tier[:2])
    return chosen

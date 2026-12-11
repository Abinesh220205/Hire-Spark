"""Program (stdin/stdout) problems that candidates can solve in Python, Java, JavaScript, C or C++,
HTML/CSS questions, and fill-in-the-blank generators.

Expected outputs of every program problem are produced by running a reference Python solution, so the
tests can never disagree with the stated problem. Parameterised problems create fresh variants on demand,
which is what lets the platform avoid repeating questions for a candidate.
"""
import random
import subprocess
import sys

IO = "\n\nInput: {i}\nOutput: {o}"


def _run_ref(solution: str, stdin: str) -> str:
    out = subprocess.run([sys.executable, "-I", "-c", solution], input=stdin, capture_output=True, text=True, timeout=10, env={})
    if out.returncode != 0:
        raise RuntimeError(out.stderr[-300:])
    return out.stdout.strip()


def _prog(diff: str, prompt: str, solution: str, inputs: list[str]) -> dict:
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=6) as pool:
        outs = list(pool.map(lambda i: _run_ref(solution, i), inputs))
    tests = [{"input": i if i.endswith("\n") else i + "\n", "expected": o} for i, o in zip(inputs, outs)]
    return dict(kind="technical", category="program", role_track=None, difficulty=diff, qtype="program", prompt=prompt,
                test_cases=tests, explanation="Read the input from standard input and print exactly the required output.")


# ------------------------------------------------------------------ static problems
STATIC = [
    ("easy", "Sum of numbers. The first line contains N, the second line contains N integers. Print their sum.",
     "n=int(input());print(sum(map(int,input().split())))", ["3\n1 2 3", "1\n-5", "5\n10 20 30 40 50", "4\n0 0 0 0", "2\n-3 3"]),
    ("easy", "Reverse a string. Read one line and print it reversed.",
     "print(input()[::-1])", ["hello", "a", "Hire Spark", "racecar", "12345"]),
    ("easy", "Even or odd. Read an integer and print Even or Odd.",
     "print('Even' if int(input())%2==0 else 'Odd')", ["4", "7", "0", "-3", "1000000"]),
    ("easy", "Factorial. Read N (0 <= N <= 15) and print N!.",
     "import math;print(math.factorial(int(input())))", ["5", "0", "1", "10", "15"]),
    ("easy", "Count vowels. Read one line and print how many vowels (a, e, i, o, u in any case) it contains.",
     "print(sum(c in 'aeiouAEIOU' for c in input()))", ["Hello World", "xyz", "AEIOU", "Programming is fun", "a"]),
    ("easy", "Largest of three. Read three integers on one line and print the largest.",
     "print(max(map(int,input().split())))", ["1 2 3", "9 4 7", "-1 -5 -3", "5 5 5", "0 100 50"]),
    ("easy", "Multiplication table. Read N and print N x 1 to N x 10, one product per line.",
     "n=int(input());print('\\n'.join(str(n*i) for i in range(1,11)))", ["2", "7", "12", "1", "9"]),
    ("medium", "Palindrome check. Read a word and print Yes if it reads the same forwards and backwards (ignore case), otherwise No.",
     "s=input().lower();print('Yes' if s==s[::-1] else 'No')", ["Madam", "hello", "a", "Level", "abca", "Noon"]),
    ("medium", "Prime check. Read N (1 <= N <= 1000000). Print Prime if N is prime, otherwise Not prime.",
     "n=int(input());print('Prime' if n>1 and all(n%i for i in range(2,int(n**.5)+1)) else 'Not prime')", ["2", "1", "97", "100", "999983", "1000000"]),
    ("medium", "Fibonacci. Read N and print the first N Fibonacci numbers (starting 0 1 1 2 ...) separated by spaces.",
     "n=int(input());a,b=0,1;r=[]\nfor _ in range(n):\n r.append(a);a,b=b,a+b\nprint(*r)", ["1", "2", "7", "10", "15"]),
    ("medium", "GCD. Read two positive integers on one line and print their greatest common divisor.",
     "import math;a,b=map(int,input().split());print(math.gcd(a,b))", ["12 18", "7 13", "100 75", "1 1", "48 180"]),
    ("medium", "Second largest. The first line is N, the second line has N integers. Print the second largest DISTINCT value, or -1 if it does not exist.",
     "input();v=sorted(set(map(int,input().split())));print(v[-2] if len(v)>1 else -1)", ["5\n1 5 3 5 2", "3\n4 4 4", "2\n1 2", "6\n-1 -2 -3 -4 -5 -6", "1\n9"]),
    ("medium", "Binary search. The first line has N and a target T. The second line has N sorted integers. Print the 0-based index of T, or -1 if absent.",
     "n,t=map(int,input().split());a=list(map(int,input().split()));print(a.index(t) if t in a else -1)", ["5 7\n1 3 5 7 9", "4 2\n1 3 5 7", "1 1\n1", "6 -4\n-9 -4 0 3 8 12", "3 10\n1 2 3"]),
    ("medium", "Word frequency. Read one line of lowercase words. Print the word that appears most often; if tied, print the alphabetically smallest.",
     "from collections import Counter;c=Counter(input().split());m=max(c.values());print(min(w for w in c if c[w]==m))", ["a b a c b a", "x y z", "to be or not to be", "one", "b b a a c"]),
    ("hard", "Longest increasing subsequence. The first line has N, the second line N integers. Print the LENGTH of the longest strictly increasing subsequence.",
     "import bisect;input();t=[]\nfor x in map(int,input().split()):\n i=bisect.bisect_left(t,x)\n if i==len(t):t.append(x)\n else:t[i]=x\nprint(len(t))",
     ["8\n10 9 2 5 3 7 101 18", "5\n5 4 3 2 1", "1\n7", "6\n0 1 0 3 2 3", "7\n1 2 3 4 5 6 7"]),
    ("hard", "Balanced brackets. Read a string made of ()[]{} and print Balanced or Not balanced.",
     "s=input();st=[];p={')':'(',']':'[','}':'{'};ok=True\nfor c in s:\n if c in '([{':st.append(c)\n elif not st or st.pop()!=p[c]:ok=False;break\nprint('Balanced' if ok and not st else 'Not balanced')",
     ["()[]{}", "(]", "([{}])", "((", "{[()]}", "]"]),
    ("hard", "Minimum coins. The first line has the AMOUNT and the number of coin types K. The second line lists K coin values. Print the fewest coins needed to make the amount, or -1 if impossible.",
     "a,k=map(int,input().split());c=list(map(int,input().split()));d=[0]+[10**9]*a\nfor i in range(1,a+1):\n for x in c:\n  if x<=i:d[i]=min(d[i],d[i-x]+1)\nprint(d[a] if d[a]<10**9 else -1)",
     ["11 3\n1 2 5", "3 1\n2", "0 1\n1", "100 4\n1 5 10 25", "27 3\n4 9 12"]),
    ("hard", "Maximum subarray sum. The first line has N, the second line N integers (may be negative). Print the largest sum of any non-empty contiguous subarray.",
     "input();a=list(map(int,input().split()));b=m=a[0]\nfor x in a[1:]:\n b=max(x,b+x);m=max(m,b)\nprint(m)", ["9\n-2 1 -3 4 -1 2 1 -5 4", "1\n-4", "4\n1 2 3 4", "5\n-3 -1 -2 -5 -4", "6\n5 -9 6 -2 3 1"]),
    ("hard", "Longest substring without repeating characters. Read one line and print the length of the longest substring with all distinct characters.",
     "s=input();b=0;st=0;seen={}\nfor i,c in enumerate(s):\n if c in seen and seen[c]>=st:st=seen[c]+1\n seen[c]=i;b=max(b,i-st+1)\nprint(b)", ["abcabcbb", "bbbbb", "pwwkew", "a", "dvdf", "abcdef"]),
]


build_program = _prog  # (difficulty, prompt, reference_solution, inputs) -> question fields (expected outputs computed)


# ------------------------------------------------------------------ parameterised problems (fresh variants)
def _gen_multiples_sum(r):
    k, n = r.choice([3, 4, 6, 7, 9, 11, 13]), r.choice([50, 100, 200, 500, 1000])
    return ("easy", f"Read N. Print the sum of all multiples of {k} that are between 1 and N (inclusive). Use N up to {n * 10}.",
            f"n=int(input());print(sum(range({k},n+1,{k})))", [str(n), "1", str(n * 2), str(k), str(n // 2 + 1)])


def _gen_count_div(r):
    a, b = r.sample([2, 3, 4, 5, 6, 7, 8, 9, 11], 2)
    return ("easy", f"Read N. Count how many integers from 1 to N are divisible by {a} or by {b}.",
            f"n=int(input());print(sum(1 for i in range(1,n+1) if i%{a}==0 or i%{b}==0))", ["10", "100", "1", str(a * b), "999"])


def _gen_power_mod(r):
    m = r.choice([7, 11, 13, 97, 1000, 10007])
    e = r.choice([2, 3, 5, 10])
    return ("medium", f"Read N. Print (N raised to the power {e}) modulo {m}.",
            f"n=int(input());print(pow(n,{e},{m}))", ["2", "10", "123", "0", "99999"])


def _gen_digit_sum_filter(r):
    k = r.choice([3, 4, 5, 7, 9])
    return ("medium", f"Read N. Print how many integers from 1 to N have a digit sum that is a multiple of {k}.",
            f"n=int(input());print(sum(1 for i in range(1,n+1) if sum(map(int,str(i)))%{k}==0))", ["10", "100", "250", "1", "999"])


def _gen_shift_string(r):
    k = r.choice([1, 2, 3, 4, 5, 7])
    return ("medium", f"Caesar shift. Read a lowercase word and shift every letter forward by {k} positions (z wraps to a). Print the result.",
            f"s=input();print(''.join(chr((ord(c)-97+{k})%26+97) for c in s))", ["abc", "xyz", "hello", "zebra", "a"])


def _gen_kth_smallest(r):
    k = r.choice([2, 3, 4])
    return ("hard", f"The first line is N. The second line has N distinct integers. Print the {k}-th smallest value, or -1 if N < {k}.",
            f"n=int(input());a=sorted(map(int,input().split()));print(a[{k - 1}] if len(a)>={k} else -1)",
            ["5\n9 1 7 3 5", f"{k - 1}\n" + " ".join(str(10 - i) for i in range(k - 1)), "6\n-5 20 0 11 4 -9", "4\n8 6 4 2", "7\n7 6 5 4 3 2 1"])


def _gen_pair_sum(r):
    t = r.choice([8, 10, 12, 15, 20])
    return ("hard", f"The first line is N. The second line has N integers. Print the number of pairs (i < j) whose sum equals {t}.",
            f"input();a=list(map(int,input().split()));print(sum(1 for i in range(len(a)) for j in range(i+1,len(a)) if a[i]+a[j]=={t}))",
            [f"6\n1 7 3 5 {t - 1} 9", "3\n1 1 1", f"4\n{t // 2} {t // 2} {t // 2} {t // 2}", "5\n0 1 2 3 4", f"2\n{t} 0"])


GENERATORS = [_gen_multiples_sum, _gen_count_div, _gen_power_mod, _gen_digit_sum_filter, _gen_shift_string, _gen_kth_smallest, _gen_pair_sum]


def generate_spec(rng: random.Random, difficulty: str | None = None) -> tuple:
    """A fresh problem spec (difficulty, prompt, solution, inputs). New constants => new prompt text."""
    for _ in range(30):
        spec = rng.choice(GENERATORS)(rng)
        if not difficulty or spec[0] == difficulty:
            return spec
    return _gen_multiples_sum(rng)


# ------------------------------------------------------------------ HTML / CSS questions
def _web(diff, prompt, checks, expl):
    return dict(kind="technical", category="web", role_track="Full Stack Developer", difficulty=diff, qtype="web", prompt=prompt,
                test_cases=checks, starter_code="<!DOCTYPE html>\n<html>\n<head>\n  <style>\n    \n  </style>\n</head>\n<body>\n  \n</body>\n</html>\n",
                explanation=expl)


WEB = [
    _web("easy", "HTML: create a page with an <h1> containing the text \"Welcome\", a paragraph <p>, and a link <a> whose href is \"https://example.com\".",
         [{"type": "text", "tag": "h1", "contains": "Welcome"}, {"type": "tag", "tag": "p"}, {"type": "attr", "tag": "a", "attr": "href", "equals": "https://example.com"}],
         "Use h1, p and a[href]."),
    _web("easy", "CSS: make every <h1> red (color: red) and center its text (text-align: center). Include an <h1> in the body.",
         [{"type": "tag", "tag": "h1"}, {"type": "css", "selector": "h1", "property": "color", "value": "red"}, {"type": "css", "selector": "h1", "property": "text-align", "value": "center"}],
         "h1 { color: red; text-align: center; }"),
    _web("medium", "HTML: build an unordered list <ul> with exactly three <li> items, and an <img> that has both a src and an alt attribute.",
         [{"type": "count", "tag": "li", "equals": 3}, {"type": "tag", "tag": "ul"}, {"type": "attr", "tag": "img", "attr": "src"}, {"type": "attr", "tag": "img", "attr": "alt"}],
         "ul > li x3 and img[src][alt]."),
    _web("medium", "CSS: give elements with class \"card\" a white background (background-color: white), padding of 16px and a border-radius of 8px. Include a <div class=\"card\">.",
         [{"type": "attr", "tag": "div", "attr": "class", "equals": "card"}, {"type": "css", "selector": ".card", "property": "background-color", "value": "white"},
          {"type": "css", "selector": ".card", "property": "padding", "value": "16px"}, {"type": "css", "selector": ".card", "property": "border-radius", "value": "8px"}],
         ".card { background-color: white; padding: 16px; border-radius: 8px; }"),
    _web("hard", "HTML + CSS: create a <form> with a text <input> (type=\"text\", name=\"email\"), a <label> and a <button type=\"submit\">. Style the button with a black background (background-color: black) and white text (color: white).",
         [{"type": "tag", "tag": "form"}, {"type": "attr", "tag": "input", "attr": "name", "equals": "email"}, {"type": "tag", "tag": "label"},
          {"type": "attr", "tag": "button", "attr": "type", "equals": "submit"}, {"type": "css", "selector": "button", "property": "background-color", "value": "black"},
          {"type": "css", "selector": "button", "property": "color", "value": "white"}],
         "form > label + input[name=email] + button[type=submit]; button { background-color: black; color: white; }"),
    _web("hard", "CSS layout: create a container <div class=\"row\"> holding two child <div>s. Make .row use display: flex with gap: 12px and justify-content: space-between.",
         [{"type": "attr", "tag": "div", "attr": "class", "equals": "row"}, {"type": "css", "selector": ".row", "property": "display", "value": "flex"},
          {"type": "css", "selector": ".row", "property": "gap", "value": "12px"}, {"type": "css", "selector": ".row", "property": "justify-content", "value": "space-between"}],
         ".row { display: flex; gap: 12px; justify-content: space-between; }"),
]


# ------------------------------------------------------------------ fill in the blanks (aptitude)
# Each item: (prompt containing ____, [accepted answers], explanation)
Blank = tuple[str, list[str], str]


def b_percent(r: random.Random) -> Blank:
    p, n = r.choice([5, 10, 12, 15, 20, 25, 30, 40, 60, 75]), r.choice([40, 80, 120, 160, 200, 240, 360, 400, 480, 600])
    v = p * n / 100
    return f"{p}% of {n} = ____", [f"{v:g}"], f"{p}/100 x {n} = {v:g}."


def b_series(r: random.Random) -> Blank:
    a, d = r.randint(2, 15), r.randint(2, 9)
    s = [a + d * i for i in range(5)]
    return f"Fill in the missing number: {s[0]}, {s[1]}, {s[2]}, ____, {s[4]}", [str(s[3])], f"The common difference is {d}."


def b_geo(r: random.Random) -> Blank:
    a, q = r.randint(1, 5), r.randint(2, 4)
    s = [a * q ** i for i in range(5)]
    return f"Fill in the blank: {s[0]}, {s[1]}, {s[2]}, {s[3]}, ____", [str(s[4])], f"Each term is multiplied by {q}."


def b_hcf(r: random.Random) -> Blank:
    import math
    g = r.choice([3, 4, 5, 6, 7, 8, 9]); a, b = g * r.randint(2, 9), g * r.randint(10, 19)
    return f"The HCF of {a} and {b} is ____", [str(math.gcd(a, b))], "Take the largest common factor."


def b_lcm(r: random.Random) -> Blank:
    import math
    a, b = r.choice([4, 6, 8, 9, 10, 12, 15]), r.choice([5, 7, 14, 18, 20, 21])
    return f"The LCM of {a} and {b} is ____", [str(a * b // math.gcd(a, b))], "LCM = a x b / HCF."


def b_speed(r: random.Random) -> Blank:
    s, t = r.choice([40, 48, 54, 60, 72, 80]), r.choice([2, 3, 4, 5])
    return f"A car travelling at {s} km/h covers ____ km in {t} hours", [str(s * t)], "Distance = speed x time."


def b_si(r: random.Random) -> Blank:
    p, rt, t = r.choice([1000, 2000, 5000, 8000]), r.choice([5, 8, 10, 12]), r.choice([2, 3, 4])
    return f"The simple interest on Rs. {p} at {rt}% per annum for {t} years is Rs. ____", [f"{p * rt * t / 100:g}"], "SI = P x R x T / 100."


def b_equation(r: random.Random) -> Blank:
    a, x, b = r.randint(2, 9), r.randint(2, 12), r.randint(1, 20)
    return f"If {a}x + {b} = {a * x + b}, then x = ____", [str(x)], f"Subtract {b}, then divide by {a}."


def b_average(r: random.Random) -> Blank:
    n = r.choice([4, 5, 6]); nums = [r.randint(5, 40) for _ in range(n)]
    nums[-1] += (n - sum(nums) % n) % n
    return f"The average of {', '.join(map(str, nums))} is ____", [f"{sum(nums) / n:g}"], "Sum divided by the count."


def b_coding(r: random.Random) -> Blank:
    k = r.randint(1, 4)
    w = r.choice(["CODE", "DATA", "TEAM", "JAVA", "LOGIC", "QUERY"])
    enc = "".join(chr((ord(c) - 65 + k) % 26 + 65) for c in w)
    return f"If each letter is moved {k} place(s) forward in the alphabet, {w} becomes ____", [enc], f"Shift every letter by {k}."


QUANT_BLANK = [b_percent, b_hcf, b_lcm, b_speed, b_si, b_equation, b_average]
LOGICAL_BLANK = [b_series, b_geo, b_coding]

VERBAL_BLANK_STATIC: list[Blank] = [
    ("She is very good ____ mathematics. (preposition)", ["at"], "Good AT a subject."),
    ("He has been working here ____ 2019. (since / for)", ["since"], "SINCE is used with a point in time."),
    ("I have lived in this city ____ ten years. (since / for)", ["for"], "FOR is used with a duration."),
    ("The meeting was cancelled ____ the bad weather. (due to / because of)", ["due to", "because of", "owing to"], "Prepositional phrase of cause."),
    ("Neither of the two answers ____ correct. (is / are)", ["is"], "'Neither' takes a singular verb."),
    ("The team ____ celebrating its victory. (is / are)", ["is"], "A team acting as one unit takes a singular verb."),
    ("If it rains tomorrow, we ____ cancel the trip. (will / would)", ["will"], "First conditional: if + present, will + verb."),
    ("She asked me ____ I had finished my work. (if / that)", ["if", "whether"], "Reported yes/no question."),
    ("The opposite of 'ancient' is ____.", ["modern", "new", "recent", "contemporary"], "Antonym."),
    ("A synonym of 'rapid' is ____.", ["fast", "quick", "swift", "speedy"], "Synonym."),
    ("The plural of 'child' is ____.", ["children"], "Irregular plural."),
    ("The past tense of 'teach' is ____.", ["taught"], "Irregular verb."),
    ("He is the ____ of the two brothers. (taller / tallest)", ["taller"], "Comparative for two items."),
    ("I look forward ____ meeting you. (preposition)", ["to"], "Look forward TO + -ing."),
    ("She insisted ____ paying the bill. (preposition)", ["on"], "Insist ON."),
    ("This is ____ honest answer. (a / an / the)", ["an"], "'Honest' begins with a vowel sound."),
    ("The scientist ____ the experiment twice before publishing. (repeat, past tense)", ["repeated"], "Simple past."),
    ("Please do not ____ the glass; it breaks easily. (spelling: dropping a heavy object hard)", ["drop"], "Verb."),
    ("He was ____ of his achievements. (adjective: feeling pleasure about)", ["proud"], "PROUD of."),
    ("The word that means 'to make something clear' is ex____. (complete the word)", ["explain", "plain"], "Explain."),
    ("Unless you ____ hard, you will not pass. (study / studied)", ["study"], "Unless + present simple."),
    ("My brother, along with his friends, ____ coming tonight. (is / are)", ["is"], "Subject is 'brother'."),
    ("She has been waiting ____ two hours. (since / for)", ["for"], "Duration."),
    ("We congratulated him ____ his success. (preposition)", ["on"], "Congratulate ON."),
]

SYN = {"happy": ["glad", "joyful", "cheerful", "content"], "big": ["large", "huge", "enormous", "vast"], "smart": ["clever", "intelligent", "bright", "wise"],
       "begin": ["start", "commence", "initiate"], "end": ["finish", "conclude", "terminate"], "help": ["assist", "aid", "support"],
       "buy": ["purchase", "acquire"], "choose": ["select", "pick", "opt"], "brave": ["courageous", "bold", "fearless"], "tired": ["weary", "exhausted", "fatigued"]}
ANT = {"hot": ["cold", "cool"], "increase": ["decrease", "reduce", "decline"], "accept": ["reject", "refuse", "decline"], "strong": ["weak", "feeble"],
       "victory": ["defeat", "loss"], "expand": ["shrink", "contract"], "generous": ["stingy", "selfish", "mean"], "ancient": ["modern", "new"],
       "arrive": ["depart", "leave"], "difficult": ["easy", "simple"]}


def b_synonym(r: random.Random) -> Blank:
    w = r.choice(list(SYN)); return f"A synonym of '{w}' is ____. (one word)", SYN[w], "Any listed synonym is accepted."


def b_antonym(r: random.Random) -> Blank:
    w = r.choice(list(ANT)); return f"An antonym of '{w}' is ____. (one word)", ANT[w], "Any listed antonym is accepted."


VERBAL_BLANK_GEN = [b_synonym, b_antonym]

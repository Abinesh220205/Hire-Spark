"""Additional technical questions: more role MCQs per tier, more coding / debug / SQL problems, JavaScript variants."""

# (role, difficulty, prompt, options, correct_index, explanation)
MCQ = [
    # ---------------- Python Developer
    ("Python Developer", "easy", "Which of these creates a list of squares for 0..4?", ["[x*x for x in range(5)]", "{x*x for x in range(5)}", "(x*x for x in range(5)).list()", "list(x*x in range(5))"], 0, "A list comprehension builds a list directly."),
    ("Python Developer", "easy", "What does `'abc'[::-1]` return?", ["'abc'", "'cba'", "'bca'", "Error"], 1, "A step of -1 reverses the sequence."),
    ("Python Developer", "medium", "What is the difference between a list and a tuple?", ["Tuples are mutable", "Lists are immutable", "Tuples are immutable and hashable if their items are", "No difference"], 2, "Tuples cannot be modified; lists can."),
    ("Python Developer", "medium", "What does the `with` statement guarantee?", ["Faster loops", "The context manager's __exit__ runs even on error", "Thread safety", "Type checking"], 1, "Context managers clean up deterministically."),
    ("Python Developer", "hard", "What is printed? `a=[1,2,3]; b=a; b+=[4]; print(a)`", ["[1, 2, 3]", "[1, 2, 3, 4]", "Error", "None"], 1, "`+=` on a list mutates in place, and b is the same object as a."),
    ("Python Developer", "hard", "Which approach lets async code call a blocking function without freezing the event loop?", ["time.sleep()", "await loop.run_in_executor(None, fn)", "Use a global lock", "Call fn() directly"], 1, "Offload blocking work to a thread/process executor."),
    # ---------------- Backend Developer
    ("Backend Developer", "easy", "Which HTTP method is idempotent and used to fully replace a resource?", ["POST", "PUT", "PATCH", "CONNECT"], 1, "PUT replaces and is idempotent."),
    ("Backend Developer", "easy", "What does a 401 status code mean?", ["Not found", "Unauthenticated", "Server error", "Created"], 1, "401 = missing/invalid credentials; 403 = authenticated but forbidden."),
    ("Backend Developer", "medium", "Why store password hashes with bcrypt/argon2 rather than SHA-256 alone?", ["They are shorter", "They are deliberately slow and salted", "They are reversible", "They need no key"], 1, "Slow salted hashes resist brute force."),
    ("Backend Developer", "medium", "What problem does pagination primarily solve?", ["Security", "Returning huge result sets in one response", "Caching headers", "CORS"], 1, "It bounds response size and query cost."),
    ("Backend Developer", "hard", "The N+1 query problem is best fixed by:", ["Adding more servers", "Eager loading / joining related rows in one query", "Removing the ORM's cache", "Using GET instead of POST"], 1, "Batch related loads with joins or IN queries."),
    ("Backend Developer", "hard", "Which technique makes a retried payment request safe to repeat?", ["Longer timeouts", "Idempotency keys", "HTTP/2", "Gzip"], 1, "The server de-duplicates by key."),
    # ---------------- Java Developer
    ("Java Developer", "easy", "Which is NOT a primitive type in Java?", ["int", "boolean", "String", "double"], 2, "String is a class."),
    ("Java Developer", "easy", "What does `static` on a method mean?", ["It belongs to the class, not an instance", "It cannot return a value", "It is thread-safe", "It is private"], 0, "Static members are shared at class level."),
    ("Java Developer", "medium", "Which interface guarantees no duplicate elements?", ["List", "Set", "Queue", "Deque"], 1, "Set rejects duplicates."),
    ("Java Developer", "medium", "What is try-with-resources used for?", ["Faster exceptions", "Automatically closing AutoCloseable resources", "Multi-threading", "Generics"], 1, "Resources are closed even if an exception is thrown."),
    ("Java Developer", "hard", "Which statement about `volatile` is correct?", ["It makes compound operations atomic", "It guarantees visibility of writes across threads", "It replaces synchronized entirely", "It prevents garbage collection"], 1, "volatile gives visibility/ordering, not atomicity of i++."),
    ("Java Developer", "hard", "Why override hashCode() when overriding equals()?", ["Required by the compiler", "Equal objects must have equal hash codes for hash collections to work", "To speed up equals", "To enable serialization"], 1, "HashMap/HashSet rely on the contract."),
    # ---------------- Full Stack Developer
    ("Full Stack Developer", "easy", "Which CSS property controls the space INSIDE an element's border?", ["margin", "padding", "gap", "outline"], 1, "Padding is inner spacing; margin is outer."),
    ("Full Stack Developer", "easy", "Which HTTP verb should a form that creates a record normally use?", ["GET", "POST", "HEAD", "TRACE"], 1, "POST creates resources."),
    ("Full Stack Developer", "medium", "What does `useEffect(fn, [])` do in React?", ["Runs on every render", "Runs once after the first render", "Runs before render", "Never runs"], 1, "An empty dependency array runs the effect on mount only."),
    ("Full Stack Developer", "medium", "Where should a JWT access token ideally NOT be stored if XSS is a concern?", ["Memory", "An HttpOnly cookie", "localStorage", "Short-lived variable"], 2, "localStorage is readable by injected scripts."),
    ("Full Stack Developer", "hard", "A page re-renders 1000 list items on each keystroke. The best first fix is:", ["Use a bigger server", "Memoize items and virtualize the list", "Disable React", "Use inline styles"], 1, "Reduce re-render work and DOM size."),
    ("Full Stack Developer", "hard", "Which header mitigates clickjacking?", ["Content-Length", "X-Frame-Options / frame-ancestors CSP", "ETag", "Accept"], 1, "It stops your pages from being framed by other sites."),
    # ---------------- Data Analyst
    ("Data Analyst", "easy", "Which measure is least affected by outliers?", ["Mean", "Median", "Range", "Variance"], 1, "The median is robust."),
    ("Data Analyst", "easy", "Which chart best shows a trend over time?", ["Pie chart", "Line chart", "Word cloud", "Treemap"], 1, "Lines show change across ordered time."),
    ("Data Analyst", "medium", "What does a LEFT JOIN return?", ["Only matching rows", "All rows from the left table plus matches from the right", "All rows from both tables", "Only unmatched rows"], 1, "Unmatched right-side columns are NULL."),
    ("Data Analyst", "medium", "A correlation of 0.9 between ice-cream sales and drownings means:", ["Ice cream causes drowning", "They move together; a confounder (summer) is likely", "Drowning causes sales", "The data is wrong"], 1, "Correlation is not causation."),
    ("Data Analyst", "hard", "Which statement about a 95% confidence interval is correct?", ["95% of data lies inside it", "The procedure captures the true value in 95% of repeated samples", "The true value is 95% likely in this one interval", "It guarantees p < 0.05"], 1, "It is a statement about the procedure's long-run coverage."),
    ("Data Analyst", "hard", "Simpson's paradox refers to:", ["A trend that reverses when groups are combined", "Random sampling error", "Normal distribution", "Overfitting"], 0, "Aggregating across groups can reverse a within-group trend."),
    # ---------------- AI/ML Engineer
    ("AI/ML Engineer", "easy", "What is a 'feature' in machine learning?", ["A model output", "An input variable used for prediction", "A loss function", "A GPU setting"], 1, "Features are inputs."),
    ("AI/ML Engineer", "easy", "Why split data into train and test sets?", ["To make training faster", "To estimate performance on unseen data", "To remove outliers", "To balance classes"], 1, "The test set measures generalization."),
    ("AI/ML Engineer", "medium", "Which technique helps reduce overfitting?", ["Adding more layers only", "Regularization / dropout / more data", "Training longer without validation", "Removing the validation set"], 1, "Regularization and more data improve generalization."),
    ("AI/ML Engineer", "medium", "What does the learning rate control?", ["Dataset size", "Step size of parameter updates", "Number of classes", "Batch count"], 1, "Too high diverges; too low is slow."),
    ("AI/ML Engineer", "hard", "Which situation is data leakage?", ["Scaling with statistics computed on the training set only", "Fitting a scaler on the full dataset before splitting", "Using cross-validation", "Dropping duplicate rows in train"], 1, "Test information leaks into training."),
    ("AI/ML Engineer", "hard", "For retrieval-augmented generation, what is the main purpose of the retriever?", ["Train the LLM", "Fetch relevant documents to ground the model's answer", "Compress the model", "Tokenize the prompt"], 1, "It supplies external context at inference time."),
    # ---------------- Software Engineer
    ("Software Engineer", "easy", "Which data structure uses FIFO ordering?", ["Stack", "Queue", "Tree", "Set"], 1, "First in, first out."),
    ("Software Engineer", "easy", "What does `git rebase` do compared with `git merge`?", ["Deletes history", "Replays commits onto another base for linear history", "Pushes to remote", "Creates a tag"], 1, "Rebase rewrites commits on a new base."),
    ("Software Engineer", "medium", "What is the average time complexity of quicksort?", ["O(n)", "O(n log n)", "O(n^2)", "O(log n)"], 1, "Worst case is O(n^2) with bad pivots."),
    ("Software Engineer", "medium", "Which principle says a class should have one reason to change?", ["Open/Closed", "Single Responsibility", "Liskov", "Dependency Inversion"], 1, "SRP, the S in SOLID."),
    ("Software Engineer", "hard", "A cache has a 'thundering herd' problem when:", ["Keys never expire", "Many requests rebuild the same expired key simultaneously", "Memory is full", "TTL is infinite"], 1, "Use request coalescing/locking or jittered TTLs."),
    ("Software Engineer", "hard", "In the CAP theorem, during a network partition a system must trade off:", ["Speed vs size", "Consistency vs availability", "Cost vs latency", "Reads vs writes"], 1, "You cannot have both under partition."),
]

# (diff, prompt, fn, starter, cases[(args, expected)], explanation, language, role_track)
CODING = [
    ("easy", "Write `reverse_words(s)` returning the words of a sentence in reverse order, joined by single spaces.", "reverse_words",
     "def reverse_words(s):\n    pass\n", [(["the sky is blue"], "blue is sky the"), (["a"], "a"), (["  hi  there "], "there hi")], "Use s.split()[::-1].", "python", None),
    ("easy", "Write `count_words(s)` returning how many whitespace-separated words a string has.", "count_words",
     "def count_words(s):\n    pass\n", [(["hello world"], 2), ([""], 0), (["  a  b  c "], 3)], "len(s.split()).", "python", None),
    ("easy", "Write `celsius_to_f(c)` converting Celsius to Fahrenheit.", "celsius_to_f",
     "def celsius_to_f(c):\n    pass\n", [([0], 32), ([100], 212), ([-40], -40)], "c * 9 / 5 + 32.", "python", None),
    ("medium", "Write `group_anagrams(words)` returning a list of groups (each sorted alphabetically), with groups ordered by their first word.", "group_anagrams",
     "def group_anagrams(words):\n    pass\n", [([["eat", "tea", "tan", "ate", "nat", "bat"]], [["ate", "eat", "tea"], ["bat"], ["nat", "tan"]]), ([[]], []), ([["a"]], [["a"]])],
     "Group by sorted letters, sort each group, then sort groups.", "python", None),
    ("medium", "Write `rotate_list(nums, k)` rotating the list right by k steps and returning a new list.", "rotate_list",
     "def rotate_list(nums, k):\n    pass\n", [([[1, 2, 3, 4, 5], 2], [4, 5, 1, 2, 3]), ([[], 3], []), ([[1, 2], 5], [2, 1])], "Use k % len(nums) and slicing.", "python", None),
    ("medium", "Write `binary_search(nums, target)` on a sorted list returning the index or -1.", "binary_search",
     "def binary_search(nums, target):\n    pass\n", [([[1, 3, 5, 7], 5], 2), ([[1, 3, 5, 7], 4], -1), ([[], 1], -1)], "Halve the range each step.", "python", None),
    ("hard", "Write `word_break(s, words)` returning True if s can be segmented into dictionary words.", "word_break",
     "def word_break(s, words):\n    pass\n", [(["leetcode", ["leet", "code"]], True), (["catsandog", ["cats", "dog", "sand", "and", "cat"]], False), (["", ["a"]], True)], "DP over prefixes.", "python", None),
    ("hard", "Write `lru_simulate(capacity, ops)`. ops is a list of ['put', k, v] or ['get', k]. Return the list of results of all 'get' operations (-1 if missing) using LRU eviction.", "lru_simulate",
     "def lru_simulate(capacity, ops):\n    pass\n", [([2, [["put", 1, 1], ["put", 2, 2], ["get", 1], ["put", 3, 3], ["get", 2], ["get", 3]]], [1, -1, 3]), ([1, [["get", 1]]], [-1])],
     "OrderedDict with move_to_end.", "python", None),
    # ---- JavaScript (Full Stack track)
    ("easy", "Write `sumEven(nums)` in JavaScript returning the sum of the even numbers in an array.", "sumEven",
     "function sumEven(nums) {\n  \n}\n", [([[1, 2, 3, 4]], 6), ([[]], 0), ([[7]], 0)], "Filter n % 2 === 0 then reduce.", "javascript", "Full Stack Developer"),
    ("easy", "Write `capitalize(s)` in JavaScript that upper-cases the first letter of every word.", "capitalize",
     "function capitalize(s) {\n  \n}\n", [(["hello world"], "Hello World"), ([""], ""), (["a"], "A")], "Split, map, join.", "javascript", "Full Stack Developer"),
    ("medium", "Write `debounceCount(events, wait)` in JavaScript: events is a sorted array of timestamps (ms). Return how many times a debounced function would fire, given it fires once after `wait` ms of silence.", "debounceCount",
     "function debounceCount(events, wait) {\n  \n}\n", [([[0, 10, 20, 200], 50], 2), ([[], 50], 0), ([[0, 100, 200], 50], 3)], "A new fire happens whenever the gap to the next event is >= wait (and after the last event).", "javascript", "Full Stack Developer"),
    ("medium", "Write `groupBy(items, key)` in JavaScript returning an object mapping each item[key] to the array of items.", "groupBy",
     "function groupBy(items, key) {\n  \n}\n", [([[{"t": "a", "v": 1}, {"t": "b", "v": 2}, {"t": "a", "v": 3}], "t"], {"a": [{"t": "a", "v": 1}, {"t": "a", "v": 3}], "b": [{"t": "b", "v": 2}]}), ([[], "t"], {})], "Reduce into an object of arrays.", "javascript", "Full Stack Developer"),
    ("hard", "Write `deepEqual(a, b)` in JavaScript comparing nested objects/arrays/primitives by value.", "deepEqual",
     "function deepEqual(a, b) {\n  \n}\n", [([{"a": [1, {"b": 2}]}, {"a": [1, {"b": 2}]}], True), ([{"a": 1}, {"a": 2}], False), ([[1, 2], [1, 2, 3]], False), ([None, None], True)],
     "Recurse over keys/indices; compare primitives with ===.", "javascript", "Full Stack Developer"),
    ("hard", "Write `flattenDepth(arr, depth)` in JavaScript flattening nested arrays up to `depth` levels.", "flattenDepth",
     "function flattenDepth(arr, depth) {\n  \n}\n", [([[1, [2, [3, [4]]]], 1], [1, 2, [3, [4]]]), ([[1, [2, [3, [4]]]], 3], [1, 2, 3, 4]), ([[], 2], [])], "Recursive reduce decrementing depth.", "javascript", "Full Stack Developer"),
]

# (diff, prompt, fn, starter, cases, explanation)
DEBUG = [
    ("easy", "`is_even` should return True for even numbers but is wrong. Fix it.\n\ndef is_even(n):\n    return n % 2 == 1", "is_even",
     "def is_even(n):\n    return n % 2 == 1\n", [([2], True), ([3], False), ([0], True)], "Even numbers have remainder 0."),
    ("medium", "`second_largest` should return the second largest distinct value (or None). Fix it.\n\ndef second_largest(nums):\n    nums.sort()\n    return nums[-2]", "second_largest",
     "def second_largest(nums):\n    nums.sort()\n    return nums[-2]\n", [([[1, 3, 2]], 2), ([[5, 5, 4]], 4), ([[1]], None), ([[2, 2]], None)], "De-duplicate first and guard for short input."),
    ("hard", "`counter` should return a dict of how many times each item appears but loses counts. Fix it.\n\ndef counter(items):\n    out = {}\n    for i in items:\n        out[i] = 1\n    return out", "counter",
     "def counter(items):\n    out = {}\n    for i in items:\n        out[i] = 1\n    return out\n", [([["a", "b", "a"]], {"a": 2, "b": 1}), ([[]], {})], "Increment instead of assigning 1."),
]

# (diff, prompt, expected, explanation)
SQL = [
    ("easy", "Return the total salary of all employees as one value.", [[465000]], "SELECT SUM(salary) FROM employees;"),
    ("easy", "Return the names of employees in the 'HR' dept ordered by name.", [["Kiran"], ["Meena"]], "WHERE dept = 'HR' ORDER BY name."),
    ("medium", "Return (dept, max_salary) for every dept ordered by dept.", [["Eng", 90000], ["HR", 60000], ["Sales", 65000]], "GROUP BY dept with MAX(salary)."),
    ("medium", "Return the names of employees earning more than the overall average salary, ordered by name.", [["Asha"], ["Lina"], ["Ravi"]], "Compare to a scalar subquery with AVG(salary)."),
    ("hard", "Return depts that have at least 2 employees earning 65000 or more, as (dept, cnt), ordered by dept.", [["Eng", 3]], "WHERE then GROUP BY dept HAVING COUNT(*) >= 2."),
    ("hard", "Return (name, running_total) of salary ordered by id using a window SUM.", [["Asha", 90000], ["Ravi", 160000], ["Meena", 210000], ["Kiran", 270000], ["John", 310000], ["Lina", 400000], ["Omar", 465000]], "SUM(salary) OVER (ORDER BY id)."),
]

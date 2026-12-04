"""Reproducible benchmark set (30 queries). Quality = fraction of `must` regexes satisfied
(+ static code validity for coding tasks). Objective, identical for both pipelines."""

BENCH_DOC_NAME = "bench_lumen_report.txt"
BENCH_DOC = """Project Lumen Technical Report. Lumen is a distributed key-value store built by the Orbit team.
Methodology: the team evaluated Lumen with a randomized benchmark of 12 workloads on a 9-node cluster.
Replication uses the Raft consensus protocol with a replication factor of 3. Median write latency was 4.2 ms
and p99 write latency was 19 ms. Limitations: tests ran only on a single data center, the dataset was limited
to 50 GB, and no network partition faults were injected. Future work: multi-region replication, tiered storage
on object stores, and formal verification of the Raft implementation. The project budget was 240000 dollars
over 18 months."""

SUMMARY_TEXT = ("Photosynthesis is the process by which green plants convert light energy into chemical energy. "
                "Chlorophyll in the chloroplasts absorbs sunlight, which drives the conversion of carbon dioxide and water "
                "into glucose and oxygen. The glucose fuels growth while the oxygen is released into the atmosphere.")

Q = lambda id, cat, text, must, **kw: {"id": id, "category": cat, "query": text, "must": must, **kw}

BENCHMARK = [
    # simple general knowledge
    Q("gen1", "general", "What is object-oriented programming?", [r"object", r"class|encapsulation|inheritance"]),
    Q("gen2", "general", "What is the capital of France?", [r"paris"]),
    Q("gen3", "general", "What is a hash table?", [r"hash", r"key", r"value|bucket|index"]),
    Q("gen4", "general", "What does HTTP stand for?", [r"hypertext", r"transfer", r"protocol"]),
    Q("gen5", "general", "What is the difference between a process and a thread?", [r"process", r"thread", r"memory|share"]),
    # summarization
    Q("sum1", "summarization", f"Summarize in two sentences: {SUMMARY_TEXT}", [r"photosynthesis|plants", r"light|sun", r"oxygen|glucose"]),
    Q("sum2", "summarization", "Summarize the concept of recursion in one paragraph.", [r"recurs", r"itself|self", r"base case|terminat"]),
    Q("sum3", "summarization", "Summarize what a REST API is.", [r"rest|api", r"http", r"resource|endpoint"]),
    Q("sum4", "summarization", "Summarize the idea of version control briefly.", [r"version|history", r"change|commit|track"]),
    # coding
    Q("code1", "code", "Write a Python function to find duplicate values in a list and explain its time complexity.", [r"def ", r"O\(n\)|linear"], code=True),
    Q("code2", "code", "Write a Python function that reverses a string.", [r"def ", r"return"], code=True),
    Q("code3", "code", "Write a Python function to check whether a number is prime.", [r"def ", r"return", r"%|sqrt"], code=True),
    Q("code4", "code", "Write a Python function to compute the nth Fibonacci number iteratively and explain its complexity.", [r"def ", r"O\(n\)|linear"], code=True),
    Q("code5", "code", "Write a Python function that merges two sorted lists into one sorted list.", [r"def ", r"return"], code=True),
    # math (calculator-verifiable)
    Q("math1", "math", "Calculate 3 * 24 * 30 * 0.12 dollars of monthly compute spend.", [r"259\.2"]),
    Q("math2", "math", "Compute 1250 + 3750 * 2 and give the total.", [r"8,?750"]),
    Q("math3", "math", "Calculate 15 * 15 * 15 for the volume of the cube.", [r"3,?375"]),
    Q("math4", "math", "Compute 100000 / 8 - 2500.", [r"10,?000"]),
    # document analysis (uses the bench document)
    Q("doc1", "document", "Analyze the uploaded report's methodology and limitations.", [r"benchmark|workload", r"single data center|50 GB|partition"], needs_doc=True),
    Q("doc2", "document", "Identify the future research directions in the uploaded report.", [r"multi-region", r"tiered|verification"], needs_doc=True),
    Q("doc3", "document", "Analyze the uploaded report and recommend what the team should fix first.", [r"partition|single data center|region"], needs_doc=True),
    Q("doc4", "document", "Compare the report's strengths and limitations in the uploaded document.", [r"latency|raft", r"limit|single|50 GB"], needs_doc=True),
    # multi-step reasoning
    Q("reason1", "general", "Explain step by step why quicksort is O(n log n) on average but O(n^2) in the worst case.", [r"pivot", r"n log n|n\s*log", r"worst"]),
    Q("reason2", "general", "Compare TCP and UDP and explain when to choose each, with trade-offs.", [r"tcp", r"udp", r"reliab|order", r"latency|speed|overhead"]),
    Q("reason3", "general", "Explain the trade-offs between SQL and NoSQL databases and recommend when to use each.", [r"sql", r"schema|scal", r"consisten|transaction"]),
    Q("reason4", "general", "Evaluate the pros and cons of microservices versus a monolith.", [r"microservice", r"monolith", r"deploy|scal|complex"]),
    # retrieval-based (facts in the bench document)
    Q("rag1", "document", "In the uploaded report, what replication factor does Lumen use?", [r"\b3\b|three"], needs_doc=True),
    Q("rag2", "document", "In the uploaded report, what was the median write latency?", [r"4\.2"], needs_doc=True),
    Q("rag3", "document", "In the uploaded report, which consensus protocol does Lumen use?", [r"raft"], needs_doc=True),
    Q("rag4", "document", "In the uploaded report, how long and how large was the project budget?", [r"240,?000", r"18 months|18"], needs_doc=True),
]

# NeuroRoute: Self-Optimizing AI Inference Architecture

NeuroRoute decides **how each answer should be computed**, not only what it says. Instead of sending every query to one fixed model, it analyzes the request, estimates complexity and risk separately, picks the cheapest model that meets the quality bar, adds retrieval or tools only when needed, scores its own confidence, and escalates only when the answer is weak.

```
request -> analyze -> complexity + risk -> route + plan graph -> (RAG || tools)
        -> generate -> validate -> verify -> confidence -> accept | escalate | stop with uncertainty
```

- **Models:** Gemma3:4b and Qwen2.5-coder:7b (local, Ollama) and Gemini (cloud, Gemini API).
- **Stack:** Python, FastAPI, SQLite, sentence-transformers + FAISS (BM25 fallback), React, TypeScript, React Flow, Recharts, Server-Sent Events.
- **Built for:** hackathon challenge SNH-AI-02, AI track.

## Measured results

All numbers below come from real runs on a **CPU-only Windows laptop** (no GPU), with local models through Ollama and `gemini-3-flash-preview` through the Gemini API. The benchmark uses 30 queries written for this project (general, summarization, code, math, reasoning, document/RAG), run once each through a fixed always-Gemini pipeline and through NeuroRoute in Balanced mode. Quality is a keyword-coverage score, not a human judgement.

| Metric (30 queries, 1 trial) | Run A: fixed | Run A: NeuroRoute | Run B: fixed | Run B: NeuroRoute |
|---|---|---|---|---|
| Avg API cost per query | $0.000651 | $0.000288 | $0.00067 | $0.00004 |
| Quality (0 to 1) | 0.967 | 1.000 | 0.967 | 0.972 |
| Avg latency | 28.1 s | 36.7 s | 18.9 s | 29.0 s |
| Avg tokens | 380.7 | 460.2 | 377 | 326 |
| Task success | 90% | 93% | 93% | 87% |

**How to read this honestly**

- **Cost was much lower in both runs** (about 56% and 94%), at about equal quality. This is the robust result.
- **Latency was higher in both runs**, because the local models run on CPU. A GPU would reduce it; this has not been measured.
- **Token use and success rate changed direction between runs**, so treat them as roughly similar, not as a win. Local model outputs vary from run to run, and the sample is small (a few queries per category).
- In Run A, 13 of the 30 fixed-baseline rows were answered by local models after the Gemini call failed, so the full-30 comparison is not clean for document, RAG and reasoning queries. On the 17 queries where the baseline really used Gemini, cost was about 98% lower, tokens about 47% lower, quality equal (1.00), and latency about 2.5 times higher (11.8 s against 29.5 s).
- "Success" requires the confidence gate to pass, so it is stricter than correctness (for example, some math answers were correct, quality 1.00, but not accepted).

Single-scenario measurements from the Playground (not averages):

| Scenario | Path | Tokens | Latency | Cost |
|---|---|---|---|---|
| Simple | Gemma3:4b | 178 | 35.1 s first run (18.2 s warm in the benchmark) | $0 |
| Coding | Qwen2.5-coder:7b | 225 | 79.9 s first run (41.8 s in the benchmark) | $0 |
| Fresh info | Web search + Gemini | 1,403 | 8.8 s | $0.0026 |
| Document | RAG + Gemini + Qwen verifier, verified at 0.85 | 2,536 | 73.8 s | $0.0037 |

## What has and has not been verified

| Area | Status |
|---|---|
| Routing, complexity and risk, planner, budgets, confidence, escalation, optimizer, calculator, RAG, benchmark runner | Implemented. **79 automated tests pass using mock providers.** Mock tests prove orchestration logic, not model quality |
| Ollama and Gemini adapters, FastAPI layer, SSE, React dashboard (7 pages) | **Run live** on the developer's machine (text, coding, fresh-info with web search, document RAG with citations and verifier, forced escalation) |
| Image input | **Run live once** (Gemini via the vision capability filter). Gemma vision is untested |
| Audio input | Implemented (Gemini only), **not verified live** |
| LangGraph wrapper (`agents/graph.py`) | Thin wrapper, **not exercised**. The tested executor is `agents/workflows.py` |
| Self-optimization | Records real outcomes and rewards. **No learned override has triggered in our runs, so no improvement from it is claimed.** The policy needs at least 5 observations on two or more models in the same context, and the router currently serves each context with one model |
| Frontend production build and lint | `npm run dev` is verified. `npm run build` and `npm run lint` were not re-verified for the final version |
| Fine-tuning and training | None. Models are used as released |

## How it works

1. **Analyzer:** category, modalities, freshness need, whether the request refers to uploaded documents.
2. **Complexity and risk:** two independent estimates. Risk covers sensitive domains and raises the quality floor and verification.
3. **Router:** quality floors by complexity and risk; four modes (Economy, Balanced, Quality, Low latency) weight quality, latency and cost; capability checks (code, vision, audio); rejected models are listed with reasons.
4. **Planner:** builds a per-request execution graph (retrieval, tools, generate, validate, verify, confidence, escalation).
5. **Tools and retrieval:** calculator (exact arithmetic), web search (Tavily, optional), document RAG with citations.
6. **Confidence:** a transparent heuristic from relevance, completeness, evidence, validity and verifier agreement. It is **not** a calibrated probability. Terse factual answers and image or audio answers are not penalized for sharing little vocabulary with the question.
7. **Escalation:** below the accept threshold, retry with a stronger model, capped at 2. If nothing reaches the bar, the answer carries an explicit uncertainty notice. Model failures trigger a labelled fallback, counted separately from escalations.
8. **Budgets:** tokens, model calls, seconds and cost are enforced during the run.
9. **Optimizer:** stores every outcome in SQLite and scores models by reward (45% success, 25% verification, 15% latency, 15% cost).
10. **Dashboard:** Overview, Playground, Live Graph, Routing Intelligence, Model Registry, Benchmark Center, Optimization. Everything shown is real backend output; `MOCK_MODE` shows a visible banner.

Local models have no monetary cost. Only Gemini cost is computed, from configurable pricing (an estimate, not a live price).

## Setup (Windows, VS Code)

Requirements: Python 3.11+, Node.js, [Ollama](https://ollama.com/download).

```powershell
ollama pull gemma3:4b
ollama pull qwen2.5-coder:7b

cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

Edit `backend\.env`. Values used for the measured results:

```
GEMINI_API_KEY=<your key>
GEMINI_MODEL=gemini-3-flash-preview
GEMINI_PRICE_IN_PER_M=0.50
GEMINI_PRICE_OUT_PER_M=3.00
GEMINI_TIMEOUT_S=40
GEMINI_THINKING_HEADROOM=2048
ACCEPT_THRESHOLD=0.70
SEARCH_PROVIDER=tavily
SEARCH_API_KEY=<optional Tavily key>
```

Never commit `.env`. Check which Gemini models your key can use before choosing `GEMINI_MODEL`; availability differs by key.

### Run (two terminals)

Terminal 1, backend (do not use `--reload`; it can leave stale processes holding port 8000):

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2, frontend:

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to 127.0.0.1:8000
```

The top bar should show "Backend connected" and "3/3 models up". API docs: http://127.0.0.1:8000/docs.

### Tests

```powershell
cd backend
pytest -q
```

## Demo scenarios (Playground)

| Scenario | Mode | What it shows |
|---|---|---|
| 1 Simple | Economy | Small local model, $0, low complexity and risk |
| 2 Coding | Balanced | Qwen plus a code validation step |
| 3 Fresh info | Balanced | Web search, then Gemini, with tokens and cost |
| 4 Document | Balanced | Upload a PDF first; retrieved passages, citations, verifier |
| 5 Escalation | Economy | Set `ACCEPT_THRESHOLD=1.01` and restart to force Gemma -> Qwen -> Gemini. This is an artificially strict threshold used to demonstrate the mechanism. Restore 0.70 afterwards |

Also try the calculator (`Calculate 3 * 24 * 30 * 0.12 dollars`), the budget limit (set model calls to 1), and **Compare with fixed pipeline** on any run.

## Reproducing the benchmark

Needs Ollama running with both models and a Gemini key. It refuses to run in `MOCK_MODE`.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python scripts/live_benchmark.py --trials 1 --limit 10   # quick pilot
python scripts/live_benchmark.py --trials 1              # all 30 queries
```

Reports are written to `backend/reports/benchmark_<timestamp>.json` and `.md`, including workloads where NeuroRoute is worse. The same benchmark can be run from the Benchmark Center page. Offline routing demo without models: `python scripts/demo_pathways.py`.

## Persistence

- **Kept across restarts:** optimizer observations (`neuroroute.db`), `.env`, benchmark report files.
- **Lost on restart (in memory):** uploaded documents and attachments (re-upload the PDF), Playground results, routing history, and benchmark history shown in the dashboard.

## Troubleshooting

- **Gemini 404 or model unavailable:** your key may not have that model. List available models and set `GEMINI_MODEL`.
- **Gemini 503 or timeouts:** temporary on Google's side. The request falls back to an available model and says so. Rerun later.
- **Answers cut off with Gemini 3:** thinking tokens count against the output limit. `GEMINI_THINKING_HEADROOM` adds room; truncation is detected from the provider's finish reason.
- **Slow local answers:** check `ollama ps`. `100% CPU` means no GPU is used. Set `OLLAMA_KEEP_ALIVE=30m` to avoid reloading the model.
- **Port 8000 already in use:** stop old processes: `Get-Process python,uvicorn | Stop-Process -Force`.
- **`.env` changes ignored:** restart the backend; the file is read at startup.
- **sentence-transformers or FAISS unavailable:** the app uses BM25 keyword retrieval (shown as `retriever: bm25` in the top bar).
- **Reset optimizer history:** delete `neuroroute.db`.

## Known limitations

- Local latency depends on hardware; results above are CPU-only.
- Confidence is heuristic and can mis-score unusual answer shapes.
- The benchmark quality score is keyword-based, the sample is small, and one trial per query was run.
- Self-optimization has no exploration step, so it cannot yet learn across models on its own.
- Image and audio paths, and the LangGraph wrapper, are not fully verified live.
- No automated frontend tests.

## Project layout

```
backend/
  app/core/        analyzer, complexity, risk, router, planner, budget, confidence, escalation, optimizer
  app/agents/      workflows.py (executor), graph.py (LangGraph wrapper)
  app/providers/   ollama, gemini, mock, registry
  app/rag/         retrieval (BM25 + embeddings/FAISS)
  app/tools/       calculator, web search
  app/evaluation/  30-query dataset, benchmark runner
  scripts/         live_benchmark.py, demo_pathways.py
  tests/           79 tests (mock providers)
frontend/          React + TypeScript dashboard (7 pages)
```

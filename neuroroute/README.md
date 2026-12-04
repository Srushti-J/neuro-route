# NeuroRoute — Self-Optimizing AI Inference Architecture

Builds an execution pathway per request: analyze → complexity + risk → route → (RAG ‖ tools) → model → validate → verify → confidence → escalate/terminate.

## Honest status (Phase 1 delivery)

| Area | Status |
|---|---|
| Analyzer, complexity, risk, router (4 modes), planner/graph, budget, confidence, escalation, optimizer, calculator, BM25 RAG, executor, benchmark runner | **Implemented and tested** (71 pytest tests, mock providers) |
| Ollama / Gemini adapters | Written; **never run against live services** (no network/Ollama in the build sandbox) |
| FastAPI layer (all required endpoints + SSE) | Written, `py_compile` only — **not executed** |
| LangGraph wrapper (`agents/graph.py`) | Thin wrapper, **not executed**. Tested executor is `agents/workflows.py` |
| Embedding RAG (sentence-transformers + FAISS) | Written, not run; BM25 fallback is what tests cover |
| SQLite persistence | Optimizer observations only (stdlib `sqlite3`, not SQLAlchemy). Request traces are in memory |
| React/Vite dashboard (7 pages, React Flow, Recharts, SSE) | **Source written; `npm install`/`vite build`/`eslint` NOT run** (no network in build sandbox). Offline checks only: TypeScript check against stubbed library types = 0 errors; live-graph reducer verified against real engine events (live graph == final graph for escalation, coding and fallback runs) |
| Vision/audio input | **Implemented, mock-tested only.** Images → Gemma (Ollama, base64) or Gemini; audio → Gemini only. Routing requires the matching capability and never substitutes a model that lacks it. Upload via `/api/attachments/upload` and the Playground “Media” button. Live behaviour of gemma3:4b vision and Gemini audio is unverified |
| Live search | Needs `SEARCH_PROVIDER=tavily` + key; otherwise reported as unavailable |
| Benchmark numbers | **None exist yet.** Run the benchmark against live models to get real ones |

Mock-provider tests prove orchestration logic, not model quality or live integration.

## Run the complete app (two VS Code terminals)

Terminal 1 — backend (from repo root):
```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Terminal 2 — frontend (from repo root):
```powershell
cd frontend
npm install
npm run lint
npm run build      # tsc + vite production build
npm run dev        # http://localhost:5173  (proxies /api to 127.0.0.1:8000)
```
Open http://localhost:5173. To skip real models while developing the UI, set `MOCK_MODE=1` in `backend/.env` — the UI then shows a MOCK MODE banner and the benchmark page warns that numbers are not real.
If `npm run build` reports type errors, they are real and unfixed in this sandbox — send them to me.

## Windows / VS Code setup (backend details)

```powershell
python --version      # 3.11+ (https://www.python.org/downloads/)
node --version        # https://nodejs.org
ollama --version      # https://ollama.com/download
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env        # then edit GEMINI_API_KEY (optional)
ollama pull gemma3:4b
ollama pull qwen2.5-coder:7b
ollama list
# Ollama usually runs as a Windows service; only run `ollama serve` if http://127.0.0.1:11434 does not respond
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Swagger: http://127.0.0.1:8000/docs · Tests: `pytest -v`

If PowerShell blocks activation: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Smoke test (verifies live integrations on your machine)
```powershell
curl http://127.0.0.1:8000/api/models/health
curl -X POST http://127.0.0.1:8000/api/inference -H "Content-Type: application/json" -d "{\"query\":\"What is object-oriented programming?\"}"
```
Check `models_used` in the response shows the real provider/model.

## Troubleshooting
- **Ollama unreachable / model not installed**: the registry marks the model unavailable with the reason and the router excludes it (visible in `route.rejected`).
- **Gemini 401/403/429**: surfaced as provider errors; the request falls back to an available model and says so.
- **Port in use**: change `--port`, and update CORS origins in `app/main.py`.
- **sentence-transformers/FAISS install fails**: the app silently uses BM25 retrieval (`/api/documents` reports `retriever`).
- **DB errors**: delete `neuroroute.db` to reset optimizer history.

## Design notes
- Confidence is a transparent heuristic (relevance, completeness, evidence, task validity, verifier agreement) — not a calibrated probability.
- Local models have no monetary cost; only Gemini cost is computed, from configurable pricing.
- Fixed baseline = always the advanced model, same tools/retrieval, no verification/escalation/adaptation.
- The adaptive policy only overrides the baseline after `MIN_OBSERVATIONS` per model in the same context, among models the router already deemed eligible.

## Frontend notes
- Pages: Overview, Playground, Live Graph, Routing Intelligence, Model Registry, Benchmark Center, Optimization.
- Live updates: `EventSource` on `/api/execution/{id}/events`; events de-duplicated by `seq` so reconnect replays are safe; final graph fetched from `/api/execution/{id}`.
- Backend changes made for the UI: `created_at` on results, richer `/api/routing/history`, `history` + `mock_mode` in `/api/benchmark/results`, timestamps in `/api/analytics/overview` series.

## Known limitations
- Analytics/results/benchmark history are in memory and reset on backend restart (only optimizer observations persist).
- Overview refreshes by polling every 4 s (not SSE).
- Graph layout is computed client-side from the real edge list; very large escalation chains may need manual zoom.
- No automated frontend tests; no browser-level verification has been done.

## Producing the evidence the hackathon asks for
1. **Pathways, offline (no models needed):** `python backend/scripts/demo_pathways.py` prints the real routing decision for easy / coding / fresh-info / moderate RAG / complex document / high-risk / calculator / vision / audio / ambiguous requests in ECONOMY and QUALITY modes.
2. **Measurable improvement vs fixed pipeline (needs live Ollama + Gemini key):**
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python scripts/live_benchmark.py --trials 3 --mode BALANCED
```
Writes `backend/reports/benchmark_<timestamp>.json` and `.md` with latency, token, cost, quality and success deltas, including any workloads where NeuroRoute is worse. It refuses to run in MOCK_MODE. The same benchmark is available from the Benchmark Center page.
3. **Latency tiers (easy ≈ fast, moderate RAG, high-risk verified):** read per-request latency in the Playground / Routing page; they depend on your hardware and are not predicted here.

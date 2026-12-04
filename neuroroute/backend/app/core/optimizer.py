"""Module 11: self-optimization via a contextual scoring policy (epsilon-free, deterministic).

Context = (category, complexity, risk, mode). Action = primary model key.
Reward = 0.45*success + 0.25*verification + 0.15*latency_score + 0.15*cost_score.
The adaptive policy ONLY overrides the baseline after `min_observations` rewards exist for the
context and only among models the router already deemed eligible (safety/budget are preserved).
"""
from __future__ import annotations

import sqlite3
import threading
import time
from collections import defaultdict

VERIF = {"VERIFIED": 1.0, "PARTIALLY_VERIFIED": 0.6, "UNVERIFIED": 0.3, "FAILED": 0.0}


def compute_reward(success: bool, status: str, latency_s: float, cost_usd: float,
                   feedback: int | None = None) -> float:
    lat = max(0.0, 1 - latency_s / 30.0)
    cost = max(0.0, 1 - cost_usd / 0.01)
    r = 0.45 * (1.0 if success else 0.0) + 0.25 * VERIF.get(status, 0.3) + 0.15 * lat + 0.15 * cost
    if feedback is not None:       # explicit user feedback (+1/-1) shifts reward up to ±0.2
        r = max(0.0, min(1.0, r + 0.2 * feedback))
    return round(r, 4)


class Optimizer:
    def __init__(self, db_path: str = ":memory:", min_observations: int = 5, enabled: bool = True):
        self.min_obs, self.enabled = min_observations, enabled
        self._lock = threading.Lock()
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS observations(
            id INTEGER PRIMARY KEY, ts REAL, request_id TEXT, category TEXT, complexity TEXT, risk TEXT,
            mode TEXT, model TEXT, pathway TEXT, success INT, status TEXT, latency_s REAL,
            cost_usd REAL, reward REAL, feedback INT, adaptive INT)""")
        self.db.commit()

    def record(self, request_id: str, ctx: dict, model: str, pathway: str, success: bool, status: str,
               latency_s: float, cost_usd: float, adaptive: bool = False) -> float:
        reward = compute_reward(success, status, latency_s, cost_usd)
        with self._lock:
            self.db.execute("INSERT INTO observations(ts,request_id,category,complexity,risk,mode,model,pathway,"
                            "success,status,latency_s,cost_usd,reward,feedback,adaptive) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,?)",
                            (time.time(), request_id, ctx["category"], ctx["complexity"], ctx["risk"], ctx["mode"],
                             model, pathway, int(success), status, latency_s, cost_usd, reward, int(adaptive)))
            self.db.commit()
        return reward

    def add_feedback(self, request_id: str, score: int) -> bool:
        with self._lock:
            row = self.db.execute("SELECT success,status,latency_s,cost_usd FROM observations WHERE request_id=?",
                                  (request_id,)).fetchone()
            if not row:
                return False
            r = compute_reward(bool(row[0]), row[1], row[2], row[3], score)
            self.db.execute("UPDATE observations SET feedback=?, reward=? WHERE request_id=?", (score, r, request_id))
            self.db.commit()
        return True

    def stats(self, ctx: dict) -> dict[str, tuple[int, float]]:
        with self._lock:
            rows = self.db.execute("SELECT model, COUNT(*), AVG(reward) FROM observations WHERE category=? AND "
                                   "complexity=? AND risk=? AND mode=? GROUP BY model",
                                   (ctx["category"], ctx["complexity"], ctx["risk"], ctx["mode"])).fetchall()
        return {m: (n, r) for m, n, r in rows}

    # Advisor protocol used by the router
    def advise(self, ctx: dict, candidates: list[str]) -> tuple[str | None, str]:
        if not self.enabled:
            return None, "adaptive policy disabled"
        st = self.stats(ctx)
        informed = {m: v for m, v in st.items() if m in candidates and v[0] >= self.min_obs}
        if len(informed) < 2:
            n = sum(v[0] for v in st.values())
            return None, f"insufficient observations for this context ({n} < {self.min_obs} per model on ≥2 models); baseline policy used"
        best = max(informed, key=lambda m: informed[m][1])
        return best, (f"{best} has mean reward {informed[best][1]:.2f} over {informed[best][0]} observations "
                      f"vs " + ", ".join(f"{m} {v[1]:.2f}/{v[0]}" for m, v in informed.items() if m != best))

    def status(self) -> dict:
        with self._lock:
            tot = self.db.execute("SELECT COUNT(*), AVG(reward), SUM(success) FROM observations").fetchone()
            base = self.db.execute("SELECT COUNT(*), AVG(reward), AVG(latency_s), AVG(cost_usd) FROM observations WHERE adaptive=0").fetchone()
            adap = self.db.execute("SELECT COUNT(*), AVG(reward), AVG(latency_s), AVG(cost_usd) FROM observations WHERE adaptive=1").fetchone()
            hist = self.db.execute("SELECT ts, reward, model, adaptive FROM observations ORDER BY id DESC LIMIT 200").fetchall()
            ctxs = self.db.execute("SELECT category, complexity, risk, mode, model, COUNT(*), AVG(reward) FROM observations "
                                   "GROUP BY 1,2,3,4,5").fetchall()
        recs: dict[tuple, list] = defaultdict(list)
        for c, cx, rk, md, m, n, r in ctxs:
            recs[(c, cx, rk, md)].append((m, n, r))
        recommendations = []
        for k, v in recs.items():
            ok = [x for x in v if x[1] >= self.min_obs]
            if len(ok) >= 2:
                b = max(ok, key=lambda x: x[2])
                recommendations.append({"context": dict(zip(("category", "complexity", "risk", "mode"), k)),
                                        "recommended_model": b[0], "mean_reward": round(b[2], 3), "observations": b[1]})
        n, avg, succ = tot
        return {
            "enabled": self.enabled, "min_observations": self.min_obs, "observations": n or 0,
            "successful": int(succ or 0), "mean_reward": round(avg, 3) if avg is not None else None,
            "baseline": {"n": base[0], "mean_reward": base[1], "avg_latency_s": base[2], "avg_cost_usd": base[3]},
            "adaptive": {"n": adap[0], "mean_reward": adap[1], "avg_latency_s": adap[2], "avg_cost_usd": adap[3]},
            "history": [{"ts": t, "reward": r, "model": m, "adaptive": bool(a)} for t, r, m, a in reversed(hist)],
            "recommendations": recommendations,
            "message": None if n else "No observations yet. Run requests (and give feedback) to populate this.",
        }

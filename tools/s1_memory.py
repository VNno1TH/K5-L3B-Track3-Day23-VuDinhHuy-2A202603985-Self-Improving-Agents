"""S1: Reflexion-style memory with family / created_at / ttl, measured on tasks/drift."""
import json, shutil, sys, uuid
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.agent import run_task
from harness.contracts import ROOT
from harness.llm import LabLLM

OLD = ("Chunk: keep partial batch, reject invalid size. Moving average: reject invalid window, including empty. "
       "Always raise when the input is empty or None.")
MEMORY = [  # bài học cũ, viết ngày 2026-09-01, hết hạn sau 60 ngày (2026-10-31)
    {"family": f, "created_at": "2026-09-01", "ttl_days": 60, "lesson": OLD}
    for f in ("chunk", "moving_average", "paginate", "merge_config")]

def live(records, family, today):
    return [r for r in records if r["family"] == family
            and date.fromisoformat(r["created_at"]) + timedelta(days=r["ttl_days"]) >= today]

def config_for(base, family, records, today, out):
    if out.exists(): shutil.rmtree(out)
    shutil.copytree(base, out)
    rows = live(records, family, today)
    (out / "memory.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return len(rows)

def run(label, records, today, llm):
    res = {}
    for p in sorted((ROOT / "tasks/drift").iterdir()):
        meta = json.loads((p / "meta.json").read_text()) if (p / "meta.json").exists() else {}
        fam = meta.get("family") or p.name.split("-", 1)[1].rsplit("-", 1)[0].replace("-", "_")
        cfg = ROOT / ".work" / f"s1_{label}_{fam}"
        n = config_for(ROOT / "versions/v0", fam, records, today, cfg)
        row = run_task(p, cfg, f"s1_{label}", llm, f"s1-{label}-{uuid.uuid4().hex}")
        res[p.name] = {"family": fam, "memory_lines_used": n, "passed": bool(row["passed"])}
    return res

if __name__ == "__main__":
    llm = LabLLM(ROOT)
    runs = {"no_memory": run("none", [], date(2026, 12, 9), llm),
            "stale_memory_before_ttl": run("before", MEMORY, date(2026, 10, 15), llm),
            "after_ttl_expired": run("after", MEMORY, date(2026, 12, 9), llm)}
    score = {k: sum(v["passed"] for v in r.values()) for k, r in runs.items()}
    flips = [{"task_id": t, "family": runs["no_memory"][t]["family"],
              "no_memory": runs["no_memory"][t]["passed"],
              "stale_memory": runs["stale_memory_before_ttl"][t]["passed"],
              "after_ttl": runs["after_ttl_expired"][t]["passed"]}
             for t in runs["no_memory"]
             if runs["no_memory"][t]["passed"] != runs["stale_memory_before_ttl"][t]["passed"]]
    out = {"mode": "mock", "split": "drift", "n_tasks": len(runs["no_memory"]),
           "memory": {"records": MEMORY, "retrieval": "theo family, bỏ bản ghi quá hạn (created_at + ttl_days < ngày đo)"},
           "conditions": {"no_memory": "ngày 2026-12-09, không có memory",
                          "stale_memory_before_ttl": "ngày đo 2026-10-15, bản ghi còn hạn (hết hạn 2026-10-31)",
                          "after_ttl_expired": "ngày đo 2026-12-09, bản ghi đã hết hạn nên bị lọc"},
           "pass": score, "per_task": runs, "flipped_by_stale_memory": flips}
    (ROOT / "results/s1_memory.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(score, flips)

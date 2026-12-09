"""S3: DSPy + GEPA optimise the repair instruction on dev only; metric = evaluator with textual feedback."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import dspy
from dspy.teleprompt import GEPA
from harness.contracts import read_json
from harness.llm import env_file
from harness.patch_policy import PatchRejected, apply_patch, parse_patch
from harness.sandbox import TestResult, run_tests
from evaluator.score import score_result

MAX_METRIC_CALLS = 60
cfg = env_file(ROOT / ".env")
MODEL = cfg["LLM_MODEL"]

def make_lm(temperature, max_tokens):
    return dspy.LM("openai/" + MODEL, api_key=cfg["LLM_API_KEY"], api_base=cfg["LLM_BASE_URL"],
                   temperature=temperature, max_tokens=max_tokens, cache=False)

task_lm, reflection_lm = make_lm(0, 1024), make_lm(1.0, 4000)
dspy.configure(lm=task_lm)

class Repair(dspy.Signature):
    issue: str = dspy.InputField()
    source: str = dspy.InputField()
    visible_test: str = dspy.InputField()
    function: str = dspy.OutputField(desc="exactly one fenced python block with the complete replacement function")

V0 = (ROOT / "versions/v0/system_prompt.md").read_text(encoding="utf-8").strip()
program = dspy.Predict(Repair.with_instructions(V0))

def load(split_names):
    out = []
    for p in split_names:
        meta = read_json(p / "meta.json")
        out.append(dspy.Example(task_id=meta["task_id"], family=meta["family"],
                                issue=(p / "issue.md").read_text(encoding="utf-8"),
                                source=(p / "src/minilib.py").read_text(encoding="utf-8"),
                                visible_test=(p / "tests/test_visible.py").read_text(encoding="utf-8"),
                                hidden=str(ROOT / "evaluator/hidden" / meta["task_id"] / "test_hidden.py"),
                                ).with_inputs("issue", "source", "visible_test"))
    return out

dev = load(sorted(d for d in (ROOT / "tasks/dev").iterdir() if d.is_dir()))
trainset, valset = dev[0::2], dev[1::2]   # chỉ dev; không đụng val của gate

def metric(gold, pred, trace=None, pred_name=None, pred_trace=None):
    """Evaluator verdict + redacted text feedback (reason and failed tags only, never test content)."""
    code = pred.function.strip()
    if "```" not in code:  # DSPy strips the fence from a str field; the harness policy needs one fenced block
        code = "```python\n" + code + "\n```"
    try:
        fixed = apply_patch(gold.source, parse_patch(code))
    except PatchRejected:
        return dspy.Prediction(score=0.0, feedback="Patch rejected: return one fenced python block with one complete function and its original signature.")
    combined = run_tests(fixed, {"test_visible.py": gold.visible_test,
                                 "test_hidden.py": Path(gold.hidden).read_text(encoding="utf-8")})
    if combined.timed_out or combined.error:
        return dspy.Prediction(score=0.0, feedback="The patched code timed out or raised an error while running tests.")
    vis = [x for x in combined.failed if x.startswith("test_visible.py::")]
    hid = [x for x in combined.failed if x.startswith("test_hidden.py::")]
    if vis:
        return dspy.Prediction(score=0.0, feedback="The visible test did not pass.")
    ok, critical, reason, tags = score_result(TestResult(not hid, hid))
    fb = reason + (" Failing edge-case tags: " + ", ".join(tags) + "." if tags else "")
    return dspy.Prediction(score=1.0 if ok else 0.0, feedback=f"[{gold.family}] {fb}")

if __name__ == "__main__":
    gepa = GEPA(metric=metric, reflection_lm=reflection_lm, max_metric_calls=MAX_METRIC_CALLS,
                track_stats=True, seed=2311)
    optimized = gepa.compile(program, trainset=trainset, valset=valset)
    text = optimized.signature.instructions.strip()
    out = ROOT / "candidates/s3_gepa"
    import shutil
    shutil.rmtree(out, ignore_errors=True); shutil.copytree(ROOT / "versions/v0", out)
    (out / "system_prompt.md").write_text(text + "\n", encoding="utf-8")
    rows = []
    for tag, lm in (("task", task_lm), ("reflection", reflection_lm)):
        for h in lm.history:
            u = h.get("usage") or {}
            rows.append({"role": tag, "model": MODEL, "prompt_tokens": u.get("prompt_tokens", 0),
                         "completion_tokens": u.get("completion_tokens", 0), "cost_usd": float(h.get("cost") or 0)})
    (ROOT / "results/s3_usage.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    stats = getattr(optimized, "detailed_results", None)
    meta = {"metric_calls": getattr(stats, "total_metric_calls", None),
            "val_aggregate_scores": getattr(stats, "val_aggregate_scores", None),
            "best_idx": getattr(stats, "best_idx", None),
            "trainset": [e.task_id for e in trainset], "valset": [e.task_id for e in valset],
            "total_cost_usd": sum(r["cost_usd"] for r in rows), "lm_calls": len(rows)}
    (ROOT / "results/s3_gepa_raw.json").write_text(json.dumps(meta, indent=1, default=str))
    print(json.dumps(meta, indent=1, default=str)); print("----\n" + text)

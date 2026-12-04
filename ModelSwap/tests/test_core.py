import json
from pathlib import Path

from mswap import golden as G
from mswap.cli import DEFAULT_GOLDEN, evaluate
from mswap.evaluate import Cache, gate, mcnemar, run_model, score_item, summarize
from mswap.models import Completion, SimModel, load_model

ITEMS = G.generate(20, seed=1)


def test_golden_is_deterministic_and_committed_file_matches():
    assert G.generate(20, seed=1) == ITEMS
    items, h = G.load(DEFAULT_GOLDEN)
    assert G.generate(60, 2026) == items and len(h) == 64


def test_golden_answers_come_from_context_only():
    for it in ITEMS:
        if it["expected"] is None:
            assert f"\n{it['field']}: " not in "\n" + it["context"]
        else:
            assert f"{it['field']}: {it['expected']}" in it["context"].splitlines()


def test_scoring():
    it = next(i for i in ITEMS if i["expected"] is not None)
    line = f"{it['field']}: {it['expected']}"
    ok = score_item(it, json.dumps({"value": it["expected"], "quote": line}))
    assert ok["correct"] and ok["grounded"] and ok["format_ok"]
    fenced = score_item(it, "```json\n" + json.dumps({"value": it["expected"], "quote": line}) + "\n```")
    assert fenced["correct"]
    para = score_item(it, json.dumps({"value": it["expected"], "quote": "paraphrased"}))
    assert para["correct"] and not para["grounded"]
    # same parser as production: prose around a complete object is accepted, a broken object is not
    assert score_item(it, "Sure! " + json.dumps({"value": 1}))["format_ok"]
    assert not score_item(it, "Sure! " + json.dumps({"value": 1})[:-1])["format_ok"]
    absent = next(i for i in ITEMS if i["expected"] is None)
    h = score_item(absent, json.dumps({"value": "2026-01-01", "quote": None}))
    assert h["hallucinated"] and not h["correct"]
    assert score_item(absent, json.dumps({"value": None, "quote": None}))["correct"]


class Perfect:
    model_id, version = "test:perfect", "1"

    def complete(self, prompt):
        it = next(i for i in ITEMS if i["prompt"] == prompt)
        v = it["expected"]
        return Completion(json.dumps({"value": v, "quote": f"{it['field']}: {v}" if v else None}), 1, 1, 1, 0)


def test_perfect_model_clears_gate_and_sim_regression_is_caught():
    perfect = summarize(run_model(Perfect(), ITEMS))
    assert perfect["accuracy"] == 1 and perfect["grounding_rate"] == 1
    inc = run_model(SimModel("incumbent-2025"), ITEMS)
    reg = run_model(SimModel("regressed"), ITEMS)
    g = gate(summarize(inc), summarize(reg), mcnemar(inc, reg))
    assert g["verdict"] == "HOLD" and not next(c for c in g["checks"] if c["check"] == "hallucination")["ok"]


def test_mcnemar_exact():
    a = [{"correct": True}] * 10 + [{"correct": False}] * 2
    b = [{"correct": False}] * 10 + [{"correct": True}] * 2
    t = mcnemar(a, b)
    assert t["incumbent_only_right"] == 10 and t["challenger_only_right"] == 2
    assert abs(t["p_value"] - 0.0386) < 1e-3
    assert mcnemar(a, a)["p_value"] == 1.0


def test_cache_makes_rerun_free(tmp_path):
    calls = {"n": 0}

    class Counting(SimModel):
        def complete(self, prompt):
            calls["n"] += 1
            return super().complete(prompt)

    m, c = Counting("fast-small"), Cache(tmp_path)
    first = run_model(m, ITEMS, c)
    n1 = calls["n"]
    second = run_model(m, ITEMS, c)
    assert n1 == len(ITEMS) and calls["n"] == n1
    assert [r["correct"] for r in first] == [r["correct"] for r in second] and all(r["cached"] for r in second)


def test_failed_call_is_scored_not_dropped():
    class Broken:
        model_id, version = "test:broken", "1"

        def complete(self, prompt):
            raise TimeoutError("endpoint timeout")

    rows = run_model(Broken(), ITEMS[:5])
    assert len(rows) == 5 and not any(r["format_ok"] for r in rows) and rows[0]["error"]


def test_spec_parsing():
    assert load_model("sim:frontier-new").model_id == "sim:frontier-new"
    for bad in ("sim:nope", "gpt"):
        try:
            load_model(bad)
            raise AssertionError
        except ValueError:
            pass


def test_report_build(tmp_path):
    r = evaluate("sim:incumbent-2025", ["sim:frontier-new"], DEFAULT_GOLDEN, tmp_path, None)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "__DATA__" not in html and r["results"]["sim:frontier-new"]["verdict"] in ("SWAP", "HOLD")


def test_cache_key_includes_params_and_skips_unpinned(tmp_path):
    from mswap.evaluate import Cache, cache_key
    from mswap.models import SimModel
    a, b = SimModel("incumbent-2025"), SimModel("incumbent-2025")
    b.params = {"temperature": 0.7}
    assert cache_key(a, "p") != cache_key(b, "p")
    c = Cache(tmp_path)
    run_model(a, ITEMS[:5], c)
    assert all(r["cached"] for r in run_model(a, ITEMS[:5], c))
    assert not any(r["cached"] for r in run_model(b, ITEMS[:5], c))     # new params, new results
    b.version = "unpinned"
    run_model(b, ITEMS[:5], c)
    assert not any(r["cached"] for r in run_model(b, ITEMS[:5], c))


def test_cli_exit_code_blocks_on_hold(tmp_path):
    from mswap.cli import main
    args = ["eval", "--cache", "", "--out", str(tmp_path)]
    assert main(args + ["--challengers", "sim:frontier-new,sim:regressed"]) == 0
    assert main(args + ["--challengers", "sim:frontier-new,sim:regressed", "--fail-on-hold"]) == 1
    assert main(args + ["--challengers", "sim:regressed"]) == 1

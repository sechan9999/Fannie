import json

import pytest

from aidr.audit import AuditLog
from aidr.checks import SimulatedExtractor, evaluate_doc, load_criteria
from aidr.cli import init
from aidr.review import lender_state, reconstruct, record_determination, record_review, run_review
from aidr.synth import generate

CLEAN = SimulatedExtractor(drop=0, no_quote=0, smooth=0)


def test_clean_extraction_matches_injected_labels():
    docs, truth = generate(10, seed=3)
    crit = load_criteria()
    for d in docs:
        from aidr.checks import build_prompt, split_systems
        outs = [CLEAN.complete(build_prompt(b)) for _, _, b in split_systems(d["text"])]
        for f in evaluate_doc(d["lender"], d["text"], outs, crit):
            assert f["status"] == truth[f["id"]], (f["id"], f["reason"])


def test_chain_detects_tampering(tmp_path):
    log = AuditLog(tmp_path)
    for i in range(3):
        log.append("note", "test", lender="X", n=i)
    assert log.verify_chain()["ok"]
    lines = log.path.read_text(encoding="utf-8").splitlines()
    ev = json.loads(lines[1])
    ev["n"] = 99
    lines[1] = json.dumps(ev)
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = AuditLog(tmp_path).verify_chain()
    assert not res["ok"] and res["seq"] == 2


@pytest.fixture()
def reviewed(tmp_path):
    docs, truth = generate(3, seed=5)
    log = AuditLog(tmp_path)
    run_review(log, "LND01", docs[0]["text"].replace("LND01", "LND01"), CLEAN, retain=True)
    run_review(log, "LND02", docs[1]["text"], CLEAN, retain=False)
    return log


def _decide(log, lender):
    for f in lender_state(log, lender)["findings"]:
        if f["status"] == "REVIEW":
            record_review(log, lender, f["id"], "GAP", "vague wording, not sufficient", "tester")
    gaps = sum(f["status"] == "GAP" for f in lender_state(log, lender)["findings"])
    record_determination(log, lender, "DEFICIENCIES" if gaps else "SATISFACTORY", "decided in test run", "tester")


def test_reconstruct_ok_vs_retention_off(reviewed):
    _decide(reviewed, "LND01")
    _decide(reviewed, "LND02")
    assert reconstruct(reviewed, "LND01")["reconstructable"]
    r = reconstruct(reviewed, "LND02")
    assert not r["reconstructable"]
    assert next(s for s in r["steps"] if not s["ok"])["step"] == "model prompts and outputs retained"


def test_override_after_determination_makes_it_stale(reviewed):
    _decide(reviewed, "LND01")
    f = next(x for x in lender_state(reviewed, "LND01")["findings"] if x["status"] == "PASS")
    record_review(reviewed, "LND01", f["id"], "GAP", "second look found a problem", "tester")
    assert lender_state(reviewed, "LND01")["determination"]["stale"]
    assert not reconstruct(reviewed, "LND01")["reconstructable"]


def test_determination_guards(tmp_path):
    docs, _ = generate(10, seed=7)
    log = AuditLog(tmp_path)
    for d in docs:
        run_review(log, d["lender"], d["text"], SimulatedExtractor(seed=1))
    st = {d["lender"]: lender_state(log, d["lender"])["findings"] for d in docs}
    rev = next(l for l, fs in st.items() if any(f["status"] == "REVIEW" for f in fs))
    with pytest.raises(ValueError, match="need review"):
        record_determination(log, rev, "DEFICIENCIES", "trying to close early", "tester")
    record_determination(log, rev, "REQUEST_INFO", "asking lender for dated evidence", "tester")
    gap = next(l for l, fs in st.items() if l != rev and any(f["status"] == "GAP" for f in fs))
    for f in st[gap]:
        if f["status"] == "REVIEW":
            record_review(log, gap, f["id"], "PASS", "checked the source line directly", "tester")
    with pytest.raises(ValueError, match="SATISFACTORY not allowed"):
        record_determination(log, gap, "SATISFACTORY", "looks fine to me", "tester")
    with pytest.raises(ValueError, match="10 characters"):
        record_determination(log, gap, "DEFICIENCIES", "short", "tester")


def test_quote_verification_prevents_missed_risk(tmp_path):
    trust = init(tmp_path / "t", 10, 7, 0, trust_llm=True)["agent_vs_truth"]
    verified = init(tmp_path / "v", 10, 7, 0, trust_llm=False)["agent_vs_truth"]
    assert trust["missed_risk"] > 0
    assert verified["missed_risk"] == 0 and verified["false_gap"] == 0


def test_static_export_matches_server_and_hides_truth(tmp_path):
    from aidr.static_export import export, snapshot
    data = tmp_path / "data"
    init(data, 6, 5, 4, False)
    log = AuditLog(data / "audit")
    snap = snapshot(log)
    assert snap["chain"]["ok"] and snap["events"] == log.events()
    for l, info in snap["lenders"].items():
        st = lender_state(log, l)
        retained = not info["missing"]
        assert retained == st["mode"]["retain_llm_records"]
        assert info["replay_ok"] is (True if retained else None)
        if st["determination"]:
            assert reconstruct(log, l)["reconstructable"] == retained
    res = export(data, tmp_path / "site")
    html = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    assert res["chain_ok"] and 'id="snapshot"' in html and "static-api" not in html.split("<script")[0]
    assert html.index('id="snapshot"') < html.index('"use strict";\nconst $')
    assert not (tmp_path / "site" / "truth.json").exists()
    assert "truth.json" not in html and '"expected"' not in html   # synthetic labels never shipped

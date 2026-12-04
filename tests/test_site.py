import json
import re

from sgfl.site import build_site


def test_site_embeds_valid_json_and_three_configs(tmp_path):
    summary = build_site(tmp_path, n=300, seed=3, sample_agree=20)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    data = json.loads(m.group(1))  # strict JSON: no Infinity/NaN
    assert [c["key"] for c in data["configs"]] == ["regex", "prov1", "prov12"]
    assert summary["regex"]["agreement"] == 1.0
    assert data["sample"]["loans"] == len(data["loans"]) >= data["sample"]["disagreements"]
    loan = data["loans"][0]
    assert set(loan["runs"]) == {"regex", "prov1", "prov12"} and loan["pages"]

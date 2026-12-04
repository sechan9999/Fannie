# SGFairLending — Selling Guide rule engine × fair-lending evaluation

[한국어](README.md) | **English**

## Projects in this repository (forecast note ideas 1–7)

All apps run on synthetic data. On every push to `main`, `.github/workflows/pages.yml` runs the tests and redeploys GitHub Pages. Index: https://sechan9999.github.io/Fannie/

| # | Forecast note idea | Project | Live demo |
|---|---|---|---|
| 1 | Turn the Selling Guide into executable rules | **SGFairLending** (this document, 1 × 5) | [https://sechan9999.github.io/Fannie/sgfairlending/](https://sechan9999.github.io/Fannie/sgfairlending/) |
| 2 | Provenance-tracked document processing | [FraudLens](FraudLens/README.en.md) (2 × 3) | [https://sechan9999.github.io/Fannie/fraudlens/](https://sechan9999.github.io/Fannie/fraudlens/) |
| 3 | Portfolio-level fraud detection agent | [FraudLens](FraudLens/README.en.md) (2 × 3) | [https://sechan9999.github.io/Fannie/fraudlens/](https://sechan9999.github.io/Fannie/fraudlens/) |
| 4 | Lender AI disclosure review assistant | [AIDisclosure](AIDisclosure/README.en.md) (4 × 6) | [https://sechan9999.github.io/Fannie/aidisclosure/](https://sechan9999.github.io/Fannie/aidisclosure/) |
| 5 | Fair-lending evaluation framework | **SGFairLending** (this document, 1 × 5) | [https://sechan9999.github.io/Fannie/sgfairlending/](https://sechan9999.github.io/Fannie/sgfairlending/) |
| 6 | GenAI audit record layer | [AIDisclosure](AIDisclosure/README.en.md) (4 × 6) | [https://sechan9999.github.io/Fannie/aidisclosure/](https://sechan9999.github.io/Fannie/aidisclosure/) |
| 7 | Model-swappable design × fast evaluator | [ModelSwap](ModelSwap/README.en.md) (7) | [https://sechan9999.github.io/Fannie/modelswap/](https://sechan9999.github.io/Fannie/modelswap/) |

### GitHub Pages site

On every push to `main`, `.github/workflows/pages.yml` runs the tests of all four apps, builds each into `_site/<app>/`, and finishes the site with `pages/finalize.py` before deploying.

| File | Role |
|---|---|
| `pages/index.html` | Landing: shared flow diagram, one card per app with a "Shows:" one-line takeaway, README links. `__BUILT__` is replaced with the build time and commit hash |
| `pages/404.html` | Served for missing addresses. Shows the requested path and links to home and the four demos. Links are absolute (`/Fannie/...`) because it can be served at any path |
| `pages/favicon.svg`, `pages/og.png` | Favicon and share preview image (1200×630) |
| `pages/finalize.py` | Copies the files above into `_site`, stamps the landing build, and adds description, canonical, favicon, Open Graph and Twitter card tags to the `<head>` of all five pages. Per-page titles and descriptions live in its `PAGES` |

- Each of the four demo pages has a shared top bar (`← Mortgage GenAI prototypes` / app name / Source). It is part of each app's template, so it also appears in local builds.
- On narrow screens (FraudLens and AIDisclosure ≤ 900px, SGFairLending ≤ 700px, ModelSwap ≤ 800px) columns stack vertically and wide tables scroll horizontally.
- Canonical and share-image URLs default to `https://sechan9999.github.io/Fannie/`; set the `SITE_URL` environment variable to deploy elsewhere.

To build the whole site locally (from the repository root):

```powershell
python -m sgfl site --out _site/sgfairlending
cd FraudLens; python -m fraudlens build --out ../_site/fraudlens; cd ..
cd ModelSwap; python -m mswap eval --cache= --out ../_site/modelswap; cd ..
cd AIDisclosure; python -m aidr --data $env:TEMP/aidr-data init; python -m aidr --data $env:TEMP/aidr-data export-static --out ../_site/aidisclosure; cd ..
Move-Item _site/fraudlens/app.html _site/fraudlens/index.html; Remove-Item _site/fraudlens/truth.json
python pages/finalize.py _site
```

---

**Live demo:** https://sechan9999.github.io/Fannie/sgfairlending/ (release gate comparing three pipelines, plus a per-loan explorer of rule traces and cited source spans; build locally with `python -m sgfl site --out site`)

A prototype combining forecast note idea 1 (turn the Selling Guide into executable rules) and idea 5 (fair-lending evaluation framework).

> The LLM reads documents and **proposes** values. A rule engine **decides** eligibility. Every extracted value carries its source page and position. Before release, differences across subgroups are tested, and the release is blocked if they exceed the limits.

## Structure

```
Documents (paystub, VOE) ─▶ Extractor (proposal + provenance) ─▶ PROV-001 provenance · PROV-002 label check ─▶ Rule engine (DOC/EMP/INC/DTI) ─▶ Decision + trace
                                                                                                │
                      Same rule engine × true values = gold decision ─────────────────────────▶ Fairness gate (by subgroup)
```

| File | Role |
|---|---|
| `rules/income_dti_rules.json` | Rule IDs, thresholds, Selling Guide citations (marked "verify") |
| `sgfl/engine.py` | Deterministic decisions. A provenance (PROV-001) or label (PROV-002) failure refers the loan before any calculation |
| `sgfl/extract.py` | `RegexExtractor` (reference), `NoisyLLMSimulator` (reproduces LLM failure modes), `LLMExtractor` (model-agnostic adapter) |
| `sgfl/llmjson.py` | Reply parsing (strips JSON fences), finding quotes in the source, OpenAI-compatible calls. All four apps copy this file; `tests/test_shared_helpers.py` fails if the copies drift |
| `sgfl/fairness.py` | AIR by subgroup, Wilson CI, two-proportion test, wrongful denials, review burden, silent errors, driver breakdown |
| `sgfl/synth.py` | Synthetic loan files. Document quality (scans) and paystub layout are designed to correlate with group |
| `sgfl/cli.py` | Runs the pipeline; writes `audit.jsonl`, `decisions.csv`, `metrics.json`, `fairness_report.md` |
| `sgfl/site.py`, `app/template.html` | Static release-gate dashboard (GitHub Pages) |

## Key design

1. **Gold vs pipeline**: gold is the same rules applied to true values. The part of a between-group difference already present in gold comes from applicant profiles; the difference between gold and the pipeline is **what the AI pipeline adds** (`AIR drop`). Separating the two is what lets a fair-lending review explain the cause.
2. **Two-stage provenance check**: PROV-001 checks that the quote matches the source and contains the value (blocks misread numbers and missing citations). Picking a different real number from the same page ("confusion") passes PROV-001, so PROV-002 checks that the quote carries the field's own label on the expected document type and that the labeled value equals the extracted value (e.g. gross pay in place of base pay, or the value from two years ago in place of last year's).
3. **Model-swappable**: `LLMExtractor` takes only a `complete(prompt) -> str` function. Quote positions are located in the source by code, not by the model.
4. **Release gate**: a gate failure returns CLI exit code 1, which blocks deployment in CI.

## Decision criteria

There are two layers: the rule engine decides each loan, and the release gate decides whether the pipeline may ship.

### 1. Per loan (rule engine)

`rules/income_dti_rules.json`. Outcomes are ELIGIBLE, INELIGIBLE, or REFER (manual review).

| Rule | Criterion | On fail |
|---|---|---|
| PROV-001 | Every extracted value links to a verbatim span on a source page | REFER |
| PROV-002 | The cited span carries the field's own label on the expected document type, and its labeled value equals the extracted value | REFER |
| DOC-001 | Paystub dated within 30 days of application | REFER |
| EMP-001 | 24+ months at current employer, else prior employment documented | REFER |
| INC-001 | Monthly base = current-period base pay × pay periods per year (52/26/24/12) ÷ 12 | Calculation |
| INC-002 | Variable income (overtime/bonus) needs 12+ months of history; averaged, but the lower current rate is used if declining | Calculation |
| DTI-001 | DTI ≤ 36% eligible; 36–45% eligible only with credit score ≥ 680 and reserves ≥ 6 months; > 45% ineligible | INELIGIBLE |

- A provenance failure (PROV-001/002) refers the loan before any income math.
- **Gold** = the same rules applied to true values; the baseline for the pipeline's decisions.
- Parameters are illustrative, modeled on Selling Guide chapters B3-3 (income) and B3-6 (DTI); citations must be verified against the current Guide.

### 2. Pipeline release (gate)

`POLICY` in `sgfl/fairness.py`. Checked for every subgroup of `group`, `geo` and `income_band` (groups with n < 30 skipped); **any violation fails the gate and blocks release** (CLI exit code 1). Each failure is labeled **safety** (a wrong automatic decision) or **equity** (AI-added disparity or review burden).

| Check | Kind | Fails when | Meaning |
|---|---|---|---|
| `air_drop` | equity | gold AIR − pipeline AIR > 0.05 | Disparity added by the AI pipeline, not by applicant profiles |
| `wrongful_denial_gap` | safety | group wrongful-denial rate − lowest group > 2 pp | Wrongful denials (gold ELIGIBLE → pipeline INELIGIBLE) concentrate in a group |
| `refer_gap` | equity | group refer rate − lowest group > 5 pp | Manual-review burden concentrates in a group |
| `decision_accuracy` | safety | accuracy of auto-decided loans (REFER excluded) < 99.5% | The pipeline's own decisions are wrong |

- AIR (adverse impact ratio) = a group's eligible rate ÷ the highest group's eligible rate.
- The gate looks at the **gap** between gold and pipeline AIR, not AIR itself, so it isolates disparity the AI adds. The common four-fifths rule (AIR < 0.8) is therefore not part of this gate.
- REFER is a safe hold, so it is left out of accuracy. The auto-decision rate (`auto_decision_rate`) is reported separately, and review burden is caught by `refer_gap`. The old `agreement` metric (REFER counted as a miss) is still reported but no longer gated.
- Thresholds (0.05, 2 pp, 5 pp, 99.5%) are illustrative policy values, not regulatory standards. 99.5% tolerates at most 0.5% wrong automatic decisions; at 98% the PROV-001-only pipeline (2.2% silent errors) would pass the safety checks.
- On synthetic data, turning on PROV-002 removes silent errors and wrongful denials but raises referrals from 25.1% to 29.4%, concentrated in groups with more scanned and layout-B documents. Failures change from 7 safety + 2 equity to 0 safety + 4 equity. Turning wrong decisions into manual reviews shifts the risk into review burden, and the gate catches that separately.

## Run

```powershell
python -m sgfl run --extractor regex --out out/regex
python -m sgfl run --extractor llm_sim --out out/llm_sim
python -m sgfl run --extractor llm_sim --no-label-check --out out/llm_sim_prov1
python -m sgfl run --extractor oai:<model> --n 50 --out out/live   # a real model (see below)
python -m sgfl site --out site
python -m pytest -q
```

## Synthetic data (n=3,000, seed=7)

Slides: [data summary slide (slide 6)](https://claude.ai/artifact/QfzjPuL4JrK6s47xaWaeUW#slide-6) · [download PPTX](docs/mortgage_genai_ideas_1-7.pptx) · [presentation script](docs/presentation_script.md)

With the `python -m sgfl run` defaults the generator makes **3,000 loan files**. Each has two pages (one paystub and one verification of employment), so **6,000 pages** in all. There are 400 employers (`Employer001`–`Employer400`), and application dates run from 2026-11-01 to 11-30. The figures below are counted directly from `generate(3000, 7)` in `sgfl/synth.py`.

**Categorical variables**

| Variable | Distribution | How it is generated |
|---|---|---|
| `group` (abstract stand-in for a protected class) | A 1,479 (49.3%) · B 954 (31.8%) · C 567 (18.9%) | drawn 50/30/20 |
| `geo` | urban 2,051 (68.4%) · rural 949 (31.6%) | rural probability A 20% · B 35% · C 60% |
| `income_band` | low 611 (20.4%) · moderate 1,679 (56.0%) · high 710 (23.7%) | base salary < $50k / < $90k / above |
| `pay_frequency` | weekly 25.4% · biweekly 24.2% · semimonthly 25.5% · monthly 24.9% | uniform |
| paystub `layout` | A 1,863 (62.1%) · B 1,137 (37.9%) | layout B probability: 70% with variable pay, 20% without |
| document `quality` | digital 2,097 (69.9%) · scan 903 (30.1%) | scan probability: rural 60%, urban 15% |
| has variable pay (overtime/bonus) | 1,039 (34.6%) | probability A 25% · B 50% · C 30% |

**Numeric variables**

| Variable | Mean | SD | Min | 25% | Median | 75% | Max |
|---|---|---|---|---|---|---|---|
| Base salary ($/yr) | 73,723 | 29,731 | 19,100 | 52,800 | 67,900 | 88,275 | 295,400 |
| Credit score | 711.3 | 51.7 | 620 | 668 | 712 | 755 | 800 |
| Reserves (months) | 6.0 | 3.5 | 0.0 | 3.0 | 6.0 | 8.9 | 12.0 |
| Monthly obligations ($) | 2,219 | 1,122 | 384 | 1,422 | 1,999 | 2,709 | 8,426 |
| Paystub age (application − pay date, days) | 16.9 | 11.7 | 1 | 8 | 16 | 23 | 60 |
| Tenure (months) | 90.5 | 51.1 | 6 | 45 | 89 | 134 | 180 |
| YTD variable pay ($, the 1,039 loans > 0) | 7,842 | 4,941 | 558 | 4,350 | 6,655 | 9,903 | 46,771 |
| Prior-year variable pay ($, 933 loans > 0) | 10,383 | 6,040 | 971 | 6,111 | 8,880 | 13,665 | 45,139 |
| Two-years-prior variable pay ($, 778 loans > 0) | 10,746 | 6,271 | 1,352 | 6,110 | 9,442 | 13,880 | 46,046 |
| Gold qualifying monthly income ($) | 6,386 | — | 1,633 | 4,581 | 5,858 | 7,690 | 26,377 |
| Gold DTI | 0.348 | — | 0.177 | 0.264 | 0.345 | 0.433 | 0.546 |

- Base salary is lognormal by group (μ = A 11.25 · B 11.05 · C 10.95, σ = 0.35), rounded to $100.
- Planted exceptions: 230 paystubs older than 30 days (7.7%) and 385 borrowers with under 24 months' tenure (12.8%). These are the rule-based REFER reasons.
- Credit score (620–800) and reserves (0–12 months) are uniform; monthly obligations are roughly monthly income × U(0.18, 0.52).

**Differences by group (deliberate correlations)**

| Group | Loans | Rural | Scanned | Layout B | Variable pay | Median base salary |
|---|---|---|---|---|---|---|
| A | 1,479 | 19.3% | 25.0% | 34.1% | 24.5% | $76,800 |
| B | 954 | 34.4% | 31.6% | 46.0% | 52.1% | $63,700 |
| C | 567 | 59.3% | 40.9% | 34.2% | 31.6% | $55,900 |

Group B has more variable pay and layout-B paystubs; group C has more rural and scanned files. This is designed so the fairness gate can catch extraction errors that follow these traits and so land differently by group.

**Gold outcome distribution** (rules applied to true values): ELIGIBLE 1,548 (51.6%) · INELIGIBLE 873 (29.1%) · REFER 579 (19.3%; EMP-001 tenure under 24 months 349, DOC-001 stale paystub 230).

## Results (n=3000, seed=7, synthetic data)

| Run | Gate (safety + equity) | Auto-decided | Auto-decision accuracy | Agreement with gold (reference) | Silent errors (B / C) | Wrongful denials (B) | REFER rural vs urban | AIR drop rural / B / C |
|---|---|---|---|---|---|---|---|---|
| regex | PASS | 80.7% | 100% | 100% | 0 / 0 | 0 | equal | 0 |
| llm_sim, PROV-001 only | FAIL (7 + 2) | 74.9% | 99.2% | 93.6% | 3.4% / 1.8% | 1.8% | 29.8% vs 22.9% | +0.091 / +0.043 / +0.042 |
| llm_sim, PROV-001+002 | FAIL (0 + 4) | 70.6% | 100% | 89.9% | 0 / 0 | 0 | 33.7% vs 27.4% | +0.083 / +0.055 / +0.051 |

PROV-002 brought **silent errors and wrongful denials to zero**. Those errors became REFERs (manual review) instead, and the review burden concentrated in groups B and C, which have more layout-B paystubs (hourly/incentive pay, where confusion is common), pushing their AIR drop over the 0.05 limit. Driver breakdown: provenance/label REFER rate is 3.6–5.3% for digital layout A, 11–17% for digital layout B, and 16–35% for scans.

Interpretation: the risk of wrong decisions is gone; what remains is **an equity problem of processing delay**. The next fix is not stricter checks but better extraction (learning layout-B labels, preprocessing scans).

The gate now shows this difference directly. With PROV-001 only, auto-decision accuracy falls to 98.6–99.5% in 7 of 8 subgroups, giving **7 safety failures**. Adding PROV-002 brings safety failures to 0; the 4 that remain are all **equity** (3 AIR drop, 1 rural refer gap).

### Running with a real model

`--extractor oai:<model>` uses any OpenAI-compatible `/chat/completions` endpoint, configured with `SGFL_BASE_URL`, `SGFL_API_KEY` and `SGFL_MODEL_VERSION` (pin it: the audit log records it). It makes one call per page, two per loan. ```` ```json ```` fences and surrounding prose in the reply are ignored, and code finds the quote on the page (spacing, case and quote-mark differences allowed; the stored quote is the page's own text). If a quote appears more than once, the occurrence on the field's labeled line is used; if that cannot be decided, the value is left unsourced and the loan is referred. Not yet validated on real documents (see Limitations).

## Limitations (fact vs assumption)

- Rule thresholds (30 days, 24 months, 36%/45%, 680, 6 months of reserves) and cited sections are **illustrative**, modeled on the Selling Guide. Do not use them for real decisions until checked against the current Guide text.
- Data and groups (A/B/C) are synthetic. Real fair-lending analysis needs real data such as HMDA and a review of protected-attribute estimation methods (e.g. BISG).
- Extraction and gate numbers come from regex-friendly synthetic `Label: value` text, with error rates set by simulator parameters. Real OCR and PDF noise, table layouts and values spanning pages are not yet exercised. Validating `LLMExtractor` and PROV-002 on 20–50 real paystubs is the next step.
- Gold (rules × true values) stands in for human underwriters. The 12-month metric "agreement between rule decisions and human underwriters" must be measured separately on a real underwriting sample.
- Gate thresholds (`fairness.POLICY`) are starting values; setting them is a matter to agree with compliance.

## Next steps

1. Encode one real Selling Guide income chapter as rules, with verbatim citations
2. Improve extraction for layout-B and scanned documents, then re-measure the REFER gap (the bottleneck left after PROV-002)
3. Connect two real models to `LLMExtractor` and compare them through the same gate (model-swap evaluator, forecast note idea 7)
4. Extend `audit.jsonl` into an audit record layer (model version, prompt hash, human decisions)

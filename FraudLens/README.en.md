# FraudLens — provenance-tracked document processing × portfolio fraud detection

[한국어](README.md) | **English**

A prototype combining forecast note idea 2 (provenance-tracked document processing) and idea 3 (portfolio-level fraud detection agent). Sister projects in the same repository: [SGFairLending](../README.en.md) (1 × 5), [AIDisclosure](../AIDisclosure/README.en.md) (4 × 6), [ModelSwap](../ModelSwap/README.en.md) (7).

> The agent finds patterns that span multiple lenders, groups them into cases, ranks them and drafts a write-up. **Only the investigator decides.** Every fact behind a case links to a page and character span in a source document, or to a system record, and the "Confirm fraud" button stays locked while any fact remains unverified.

**Live demo:** https://sechan9999.github.io/Fannie/fraudlens/ (GitHub Pages; on every push to `main`, `.github/workflows/pages.yml` runs the tests and rebuilds)

## Flow

```
Documents from 12 lenders ─▶ Extractor (proposes value + quote + position) ─▶ Verifier: CONFIRMED / ESTIMATED / UNSUPPORTED
                                                                                   │
       4 cross-lender detectors ◀────── UNSUPPORTED values are not used in detection ─┘
             │
       Case grouping (union-find) ─▶ Score & rank ─▶ Agent draft ─▶ Investigator app (check source → decide → export)
```

| Status | Meaning | In the app |
|---|---|---|
| CONFIRMED | Quote matches the source position, label is right, value equal (or a system record) | Green |
| ESTIMATED | Value present but no citation (estimate) | Yellow, investigator check needed |
| UNSUPPORTED | Citation present but the source says a different value | Red, excluded from detection |
| HUMAN_VERIFIED | Investigator checked the source and confirmed it with a note | Blue (created only in the app) |

## Detectors

| Detector | Pattern | Why a single lender cannot see it |
|---|---|---|
| SHARED_EMPLOYER | An employer phone number not in the verification registry recurs on loans at 3+ lenders | Each lender sees only 1–2 loans |
| MULTI_PRIMARY(_3PLUS) | The same borrower applies for 2 (3+) different homes as a primary residence within a year | Each lender sees only one home |
| APPRAISAL_OUTLIER | The same appraiser values 3+ properties more than 15% above the AVM | Spread across lenders |
| DUPLICATE_PAYSTUB | Different borrowers submit paystubs with the same employer, pay date, base pay and year-to-date totals | The same template is submitted to different lenders |

The synthetic data contains 13 real fraud rings together with **legitimate look-alikes**: small legitimate employers missing from the registry, two primary residences due to a job move, refinancing the same home, aggressive but honest appraisers, and union pay scales at large employers (identical paystubs that are legitimate). Duplicate paystubs from large employers are down-weighted.

## Decision criteria

There are three layers: each extracted value gets an evidence status, detectors and a score rank cases for review, and the investigator decides fraud. **The agent never decides fraud.**

### 1. Evidence status per extracted value

| Status | Criterion | Used in detection |
|---|---|---|
| CONFIRMED | Quote matches the source span, label matches, value equal (or a system record) | Yes |
| ESTIMATED | Value present but no citation | Yes, needs investigator check |
| UNSUPPORTED | Citation present but the source says a different value | No |
| HUMAN_VERIFIED | Investigator checked the source and left a note (5+ characters) | App only |

### 2. Case detection and score (`fraudlens/detect.py`)

| Detector | Condition | Weight |
|---|---|---|
| SHARED_EMPLOYER | Unregistered employer phone on 3+ loans across 3+ lenders | 3.0 |
| MULTI_PRIMARY / _3PLUS | Same borrower claims 2 / 3+ different homes as primary residence within a year | 1.5 / 4.0 |
| APPRAISAL_OUTLIER | Same appraiser values 3+ properties above 115% of AVM | 2.5 |
| DUPLICATE_PAYSTUB | Different borrowers submit identical paystubs (×0.3 for employers with 20+ loans) | 3.0 |

- Score = Σ weight × (1 + ln strength) × (1 + 0.15 × (lenders − 1)); spanning more lenders scores higher.
- Score ≥ 4.0 goes to the **review queue**; below goes to **monitoring** (no decision needed, re-scored every build).

### 3. Investigator decision (app)

| Decision | Condition |
|---|---|
| Confirm fraud | Enabled only when every supporting fact is CONFIRMED or HUMAN_VERIFIED |
| False positive | Always available |
| Need more info | Always available |

- Every decision needs a note of at least 10 characters.
- The 4.0 threshold and weights are illustrative values fitted to this synthetic data; recalibrate on real investigator decisions.

## Run

Run from the `FraudLens` folder.

```powershell
cd FraudLens
python -m fraudlens build --out out
python -m pytest -q
python -m fraudlens score decisions.json --truth out/truth.json
```

Open `out/app.html` in a browser (no server needed). Decisions are stored in the browser's localStorage, and "Export decisions" downloads `decisions.json`. `truth.json` is for evaluation only and is never included in the app (checked by a test).

Real model: `python -m fraudlens build --model oai:<model> --n 100 --out out_live`. It uses an OpenAI-compatible endpoint configured with `FRAUDLENS_BASE_URL`, `FRAUDLENS_API_KEY` and `FRAUDLENS_MODEL_VERSION`, and makes one call per page (three per loan) for every field on that document. ```` ```json ```` fences and surrounding prose are ignored, and code finds the quote in the source (spacing and case differences allowed). A quote that appears more than once is bound to the field's labeled line; if that cannot be decided it is treated as uncited (ESTIMATED). Not yet validated on real documents.

## Synthetic data (seed=7, 1,588 loans)

With the `python -m fraudlens build` defaults (`--seed 7 --n 1400`) the generator makes **1,588 loans**. Each has three pages (loan application summary, paystub, appraisal summary), so **4,764 pages** in all. Loans are spread over 12 lenders (LND01–LND12), 121–146 each, with application dates from 2026-01-15 to 12-17. The figures below are counted directly from `generate(7, 1400)` in `fraudlens/synth.py`.

**Composition**

| Set | Loans | What it is |
|---|---|---|
| Background loans | 1,400 | random profiles |
| 13 fraud rings | 60 (3.8%) | fake employer: 4 rings, 22 loans · occupancy fraud: 4 rings, 12 · appraisal inflation: 2 rings, 16 · reused paystub template: 3 rings, 10. Rings have 3–9 loans, each split over 3–5 lenders |
| Benign look-alikes | 128 (8.1%) | small real employers missing from the registry 32 · relocation (two primary residences 7–9 months apart) 24 · refinance (same address twice) 24 · honest but high-valuing appraisers 36 · large-employer staff on a union pay scale with identical paystubs 12 |

Look-alikes outnumber fraud loans two to one on purpose, so simple rules produce false positives.

**Categorical variables**

| Variable | Distribution |
|---|---|
| Occupancy | Primary Residence 1,360 (85.6%) · Investment Property 228 (14.4%) |
| Employer in registry | yes 1,268 (79.8%) · no 320 (20.2%) |
| Document quality | digital 1,285 (80.9%) · scan 303 (19.1%) |
| Employer type | six large employers 39.5% · small employers 60.5% |
| Distinct entities | borrowers 1,556 · employers 303 · appraisers 122 · property addresses 1,576 |

**Numeric variables**

| Variable | Mean | SD | Min | 25% | Median | 75% | Max |
|---|---|---|---|---|---|---|---|
| Loan amount ($) | 303,380 | 85,180 | 150,000 | 232,000 | 301,000 | 379,000 | 450,000 |
| AVM value ($) | 380,304 | 110,029 | 168,000 | 290,250 | 373,500 | 474,000 | 634,000 |
| Appraised value ($) | 382,219 | 112,080 | 154,000 | 292,250 | 376,000 | 473,000 | 711,000 |
| Appraised / AVM | 1.006 | 0.060 | 0.818 | 0.969 | 1.003 | 1.040 | 1.390 |
| Loan / AVM (LTV) | 0.802 | 0.057 | 0.700 | 0.753 | 0.802 | 0.851 | 0.901 |
| Biweekly base pay ($) | 3,225 | 1,180 | 764 | 2,376 | 3,023 | 3,815 | 8,825 |
| Annualized base pay ($) | 83,842 | 30,689 | 19,862 | 61,763 | 78,592 | 99,178 | 229,454 |
| YTD gross ($) | 34,882 | 24,190 | 195 | 16,105 | 31,301 | 48,735 | 156,254 |
| Paystub age (days) | 14.3 | 6.7 | 3 | 9 | 14 | 20 | 25 |

- 24 loans have an appraised value above AVM × 1.15. They mix the 16 appraisal-ring loans (AVM × 1.2–1.4) with some honest ones, so a single loan cannot tell them apart.
- Fake-employer ring loans have base pay inflated 1.6–2.2× over normal.

**Extraction** (`extract_all`, seed 11): 17 facts per loan (14 extracted from documents plus 3 system records), 26,996 in all. CONFIRMED 26,505 (98.2%) · ESTIMATED 256 (0.9%) · UNSUPPORTED 235 (0.9%). Counting document-extracted values only, the unsupported share is 2.2% (results table below).

## Results (seed=7, 1,588 loans, 12 lenders, synthetic data)

| Metric | Value |
|---|---|
| Share of unsupported extracted values (idea 2's 12-month metric) | 2.2% overall · 8.5% scanned · 0.7% digital |
| Cases | 38 |
| Top-10 precision / false-positive rate (idea 3's metric, assuming the investigator decides correctly) | 90% / 10% |
| Top-20 precision / ring recall | 50% / 77% |
| Top-30 ring recall | 92% (12/13) |
| Share of top fraud cases invisible from a single lender's data | 100% (seed 7) |

### Review queue and monitoring

Only cases scoring at or above the threshold (`--review-threshold`, default 4.0) enter the review queue; the rest go to **monitoring**. Monitored cases need no decision; they are re-scored on every build and move to the review queue if new loans push them over the threshold. Investigators can open them at any time by choosing "Monitoring" in the app.

| Metric (seed 7) | Value |
|---|---|
| Review queue / monitoring | 22 / 16 cases |
| Reduction in investigator workload | 42% |
| Fraud-ring recall in the review queue | 92% (same as without a threshold) |
| Real fraud cases sent to monitoring | 0 |

Caution: 4.0 was chosen by looking at this synthetic data's score distribution. A threshold fitted to the same data makes performance look optimistic. In practice it should be reset once investigator decisions accumulate. Also, if some loans in a ring drop out because of extraction errors, the score can fall below the threshold (e.g. a 3-home ring seen as 2 homes scores 2.92). Re-scoring in monitoring reduces this risk but does not remove it.

Observations:
- **The one missed ring (OCC-3) was missed because of unsupported extraction.** Of its three loans, one had an UNSUPPORTED borrower ID and another an UNSUPPORTED address, which broke the link. Unsupported extraction is not just an audit problem; it directly cuts detection recall.
- False positives ranked 11–20 are mostly "small legitimate employers missing from the registry." Once investigator decisions accumulate, the weight for this type can be adjusted.
- Large rings such as the appraisal ring can put 3+ loans at one lender, making them visible to a single lender (confirmed in the seed 3 test). The "cross-lender only" flag is computed per case.

## Limitations (fact vs assumption)

- All data, lenders, employers and borrowers are synthetic. Nothing reflects real Fannie Mae data, detection rules or thresholds.
- The extractor is a simulator mimicking LLM failure modes (missing citations, misread numbers). Connecting a real model is a next step.
- Precision and recall are measured against synthetic ground truth. In real operations the investigator's decision is the ground truth, and the 12-month metrics are computed from those decisions with the `score` command.
- Borrower IDs are assumed to be tokenized. Real cross-lender matching first needs a legal basis for processing personal data and an isolation design (hashing, access control).

## Next steps

1. Route UNSUPPORTED key fields (borrower ID, address, phone) to re-extraction and a human-check queue, and measure recall recovery
2. Calibrate detector weights from investigator decisions (fewer false positives from small legitimate employers)
3. Connect a real model extractor and compare unsupported-extraction rates by model
4. Store decisions and verifications in the audit record layer (idea 6)

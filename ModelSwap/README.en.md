# ModelSwap — model-swappable design × fast evaluator

[한국어](README.md) | **English**

A prototype for forecast note idea 7. It pairs with [SGFairLending](../README.en.md) (1 × 5), [FraudLens](../FraudLens/README.en.md) (2 × 3) and [AIDisclosure](../AIDisclosure/README.en.md) (4 × 6) in the same repository. It answers "can we switch to the new model?" against a golden question set in seconds to minutes instead of a day.

**Live demo:** https://sechan9999.github.io/Fannie/modelswap/

> The pipeline knows a model only as `complete(prompt)`. Swapping models means changing a config string (`sim:frontier-new`, `oai:<model>`). Whether to swap is not a gut call; it is decided by whether the challenger passes the **swap gate** relative to the incumbent model.

## Components

| File | Role |
|---|---|
| `golden/golden_v1.jsonl` | 240 golden questions (4 categories × 60). Byte-for-byte reproducible from the seed, version pinned by SHA-256 |
| `mswap/golden.py` | Golden set generator. Every answer is either in the accompanying document or definitely absent from it (no reliance on the model's background knowledge) |
| `mswap/models.py` | Adapters: `SimModel` (4 mock models with per-failure-mode probabilities), `OpenAICompatible` (any /chat/completions-compatible endpoint, standard library only) |
| `mswap/evaluate.py` | Scoring, cache, per-category accuracy with Wilson CI, exact McNemar test, swap gate |
| `app/template.html` | Report app: leaderboard, per-category bars with confidence intervals, gate results, per-item diff explorer |

## Categories and scoring

| Category | What it tests |
|---|---|
| extraction | Extract a field value verbatim from the document |
| near_miss | Confusable numbers on the same page (base pay vs gross pay, appraised value vs prior sale price) |
| disclosure | Sentence-type values from AI-use disclosures |
| abstention | Field absent from the document → `null` is correct. Inventing a value is a hallucination |

Each item records format validity (JSON), correctness, **grounding** (is the quote identical to a line of the document, and does it contain the value), and hallucination.

## Decision criteria

A challenger gets SWAP only if it passes **every** check below; any failure means HOLD (`POLICY` and `gate()` in `mswap/evaluate.py`).

### 1. Per-item scoring

| Item | Criterion |
|---|---|
| Format | Response is valid JSON |
| Correct | Value equals the answer; for abstention, `null` is correct |
| Grounded | Quote equals a line of the document and contains the value |
| Hallucination | Value invented when the document does not contain it |

Failed API calls are scored as format failures, not dropped.

### 2. Swap gate

| Check | Passes when |
|---|---|
| `category:<name>` | Each of the 4 categories drops ≤ 2 pp vs the incumbent |
| `hallucination` | Hallucination rate ≤ incumbent's |
| `grounding` | Grounding rate ≥ 98% |
| `format` | Format validity ≥ 99% |
| `overall accuracy not lower` | Overall accuracy ≥ incumbent's (McNemar p reported, not gated) |

- Higher average accuracy still means HOLD if one category collapses or hallucination rises (`sim:regressed`).
- Thresholds (2 pp, 98%, 99%) are illustrative; with 60 items per category a 2 pp gap is not statistically certain, so per-category 95% CIs are shown alongside.

## Run

```powershell
cd ModelSwap
python -m mswap golden
python -m mswap eval
python -m pytest -q
```

Comparing real models (any endpoint exposing an OpenAI-compatible API):

```powershell
$env:MSWAP_BASE_URL="https://<endpoint>/v1"; $env:MSWAP_API_KEY="<key>"
python -m mswap eval --incumbent oai:<current-model> --challengers oai:<new-model>
```

Responses are cached in `.cache/` by `(model, version, hash of prompt + generation parameters)`, so re-runs cost nothing. Changing `MSWAP_PARAMS` (JSON, default `{"temperature": 0}`) counts as a new result. Without `MSWAP_MODEL_VERSION` (unpinned) a vendor could change the model under the same name, so results are **not cached** and a warning is printed. Failed calls are not discarded; they are scored as format failures. Replies are parsed with the same parser the other apps' extractors use (`mswap/llmjson.py`), so the format check measures what the pipeline would actually accept.

Exit code: 1 when every challenger is HOLD, 0 if any is SWAP. With `--fail-on-hold`, any HOLD exits 1. Use it to block a swap in CI.

## Results (mock models, golden v1 `cd70964c3932`, 240 items)

| Model | Accuracy | Hallucination rate | Verdict | Failed checks |
|---|---|---|---|---|
| sim:incumbent-2025 (incumbent) | 91.3% | 8.3% | - | - |
| sim:fast-small | 85.0% | 10.0% | HOLD | 3 categories, hallucination, grounding, format, overall |
| sim:frontier-new | 98.3% | 3.3% | **SWAP** | none (McNemar p=0.0002) |
| sim:regressed | 95.0% | 15.0% | HOLD | abstention category, hallucination, grounding |

`sim:regressed` beats the incumbent's average accuracy by 3.8 pp, but it invents missing fields nearly twice as often, so the swap is blocked. A leaderboard that looked only at the average would have passed it.

## Limitations (fact vs assumption)

- Mock models' error rates, latency and prices are illustrative assumptions, not claims about real model performance.
- At 60 items per category, a 2 pp difference is not statistically certain. Per-category 95% CIs are reported alongside; increase items per category before real use.
- "Time to swap a model" (the 12-month metric) includes contracting, security review and deployment, not just evaluation. This app shortens the evaluation and decision part.
- Once a golden set is public, models may have trained on it (contamination). Keep the operational golden set private and issue new versions periodically.

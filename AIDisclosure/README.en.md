# AIDisclosure — lender AI disclosure review assistant × GenAI audit record layer

[한국어](README.md) | **English**

A prototype combining forecast note idea 4 (lender AI disclosure review assistant) and idea 6 (GenAI audit record layer). It pairs with [SGFairLending](../README.en.md) (1 × 5), [FraudLens](../FraudLens/README.en.md) (2 × 3) and [ModelSwap](../ModelSwap/README.en.md) (7) in the same repository.

> An agent reads a lender's AI-use disclosure and checks it criterion by criterion. Every step — model calls (prompt, output, model version), rule evaluations, human overrides and the final determination — goes into a **hash-chained, append-only audit record**. When an audit request comes in, one button checks whether the determination can be rebuilt from the record alone.

**Live demo (serverless static version):** https://sechan9999.github.io/Fannie/aidisclosure/

The static version embeds the audit record as of publication (events, retained prompts/outputs/documents, rule replay results) in the page, and a small in-browser module (`app/static-api.js`) answers the same `/api/*` requests as the local server. Overrides and determinations made by visitors extend the published hash chain and are stored only in that browser (localStorage); "Export my events" downloads them as JSON and "Reset my events" clears them. Editing the stored record turns the audit chain BROKEN. Rule replay uses results computed by the Python rule engine at publication time. Build: `python -m aidr --data <dir> export-static --out <site>`.

## Flow

```
Disclosure ─▶ Model call (per system, value + quote) ─▶ Quote check ─▶ Deterministic criteria AI-01..08 ─▶ Reviewer override ─▶ Determination
    │               │ prompt/output/model version          │ findings snapshot             │ reason required  │ rules enforced
    └───────────────┴──────────────────────────────▶ events.jsonl (hash chain) + blobs/ (SHA-256 content-addressed store)
                                                                       │
                                  Reconstruction: re-read document, prompts, outputs → replay rules → re-apply overrides → compare hashes
```

| File | Role |
|---|---|
| `rules/criteria.json` | Review criteria AI-01..08 (illustrative; see Limitations) |
| `aidr/checks.py` | Per-system extraction prompts, simulated extractor, quote check, criteria evaluation |
| `aidr/audit.py` | Hash-chained event log, content-addressed blob store, tamper check |
| `aidr/review.py` | Runs the agent review, derives state from events, override/determination rules, reconstruction |
| `aidr/server.py`, `app/index.html` | Reviewer app (standard-library HTTP server) |
| `aidr/static_export.py`, `app/static-api.js` | Serverless static build (GitHub Pages) |
| `aidr/metrics.py` | Reconstructable share; agent results vs synthetic ground truth |

## Finding statuses

| Status | Meaning |
|---|---|
| PASS | Criterion met with a verified quote |
| GAP | Missing disclosure, validation older than 12 months, prompts not retained, no human oversight, etc. |
| REVIEW | Needs a human: vague wording ("periodically", etc.), no date, **quote does not match the source**, field missed by the extractor |
| N/A | Not applicable (e.g. fair lending testing for a system unrelated to credit decisions) |

## Decision criteria

There are two layers: rules set each criterion's finding, and the reviewer makes the lender determination under rules the server enforces.

### 1. Per-criterion findings (`rules/criteria.json`, `aidr/checks.py`)

| Criterion | Content | Applies to |
|---|---|---|
| AI-01 | Inventory complete: vendor, model type, purpose, credit decision impact | All |
| AI-02 | Human oversight for credit-impacting use | Credit-impacting |
| AI-03 | Validation evidence within the last 12 months (365 days) | All |
| AI-04 | Fair lending testing within the last 12 months | Credit-impacting |
| AI-05 | Third-party AI held to the same controls | Third-party |
| AI-06 | GenAI records retained: prompts, outputs, uploads, 3+ years | Generative |
| AI-07 | Model change management | All |
| AI-08 | Incident and escalation process | All |

| Result | Condition |
|---|---|
| PASS | Criterion met with a verified quote |
| GAP | Not disclosed, no oversight (AI-02), evidence older than 12 months (AI-03/04), retention missing items or under 3 years (AI-06) |
| REVIEW | Vague wording ("periodically", "as needed", ...), no date, quote does not match source, field missed by extractor, scoping fields unconfirmed |
| N/A | Not applicable |

### 2. Lender determination (`aidr/review.py`, server-enforced)

| Determination | Allowed when |
|---|---|
| SATISFACTORY | No REVIEW and no GAP findings remain |
| DEFICIENCIES | No REVIEW findings remain |
| REQUEST_INFO | Always |

- Overrides and determinations need a reviewer name and a reason of at least 10 characters.
- A change after a determination marks it stale, and reconstruction fails.
- **Reconstructable** = hash chain intact; a determination is recorded and not stale; the disclosure, criteria version, prompts and outputs are all retained; replaying the rules reproduces the recorded findings; re-applying human overrides reproduces the findings at determination time.
- Criteria and thresholds (12 months, 3 years) are illustrative, derived from a summary of 2026 AI governance expectations; verify against the source text.

## Run

Run from the `AIDisclosure` folder.

```powershell
cd AIDisclosure
python -m aidr init
python -m aidr serve
python -m aidr verify
python -m aidr reconstruct LND01
python -m pytest -q
```

`init` resets `data/` and reviews disclosures from 10 synthetic lenders. Seven are decided by a simulated reviewer (to demonstrate the metrics); the other three can be decided by hand in the app. The app opens at http://127.0.0.1:8790. Baseline for comparison: `python -m aidr --data data_trust init --trust-llm` (quote check off).

Real model: `python -m aidr init --model oai:<model>` reviews the synthetic disclosures, and `python -m aidr review LND99 disclosure.txt --model oai:<model>` reviews one document of your own and adds it to the audit log. Environment: `AIDR_BASE_URL`, `AIDR_API_KEY`, `AIDR_MODEL_VERSION` (pin it: the audit log records it). The document needs a `Submitted: YYYY-MM-DD` line and `## System N: <name>` sections.

Quote verification tolerates how real disclosures are written: any case, bold labels (`**Vendor:**`) and bullets, `-` instead of `:`, extra spaces, and values that continue onto the next line. A quote that is not that field's line, or a value that differs from the source line (a model smoothing the answer), is still UNSUPPORTED. The stored quote is the source text, not the model's copy, and highlighting searches only inside that system's section. The vague-wording check covers every field a criterion rests on (for example Purpose in AI-01).

In the static GitHub Pages build, the reconstruction step "rule evaluation replays" shows the result of the Python rule engine run when the page was published; the browser does not re-run the rules. A true replay is `python -m aidr reconstruct <lender>`.

## Results (seed=7, 10 lenders, 312 findings, synthetic data)

| Metric | Quote check on | Quote check off (`--trust-llm`) |
|---|---|---|
| Missed risk (truth is GAP/REVIEW but PASS) | **0 / 29** | 3 / 29 |
| False GAP | 0 | 0 |
| Exact match with truth | 76.6% | 91.7% |
| Routed to a human (truth is PASS but REVIEW) | 67 | 22 |

| Audit record metric (idea 6's 12-month metric) | Value |
|---|---|
| Hash chain | 117 events, no problems |
| Determinations reconstructable on audit request | 6 / 7 (86%) |
| Cause of the reconstruction failure | LND04: reviewed with a vendor GenAI tool with prompt/output retention off → only hashes remain |

Interpretation:
- With the quote check off, agreement looks higher, but 3 findings pass as PASS where the model turned a vague or stale answer into a plausible sentence. With it on, missed risk drops to 0 at the cost of 67 findings routed to human review. Idea 4's "shorter review time" and "missed risk" trade off against each other, and the current design puts zero missed risk first.
- Most human routing happens because if any scoping field (Vendor, Model Type, Credit Decision Impact) is unconfirmed, all of that system's criteria go to REVIEW. Re-extracting only those fields would reduce it (next step 1).
- The reconstruction failure comes from the **retention setting**, not the record layer. It puts a number on the note's risk that "vendor systems may not retain records."

## Limitations (fact vs assumption)

- The criteria in `rules/criteria.json` are **illustrative, built from a summary** of Fannie Mae's 2026 lender AI governance expectations. They are not the actual Selling Guide or Lender Letter text, and thresholds such as 12 months and 3 years are assumptions. Check against the source text before real use.
- Disclosures, lenders and vendor names are all synthetic. The extractor is a simulator mimicking LLM failure modes (missing fields, missing citations, turning vague answers into confident ones).
- The reviewer name is just an input with no authentication. Real operation needs identity verification, separated write permissions and external anchoring (e.g. periodic hash notarization).
- The simulated reviewer exists only to demonstrate metrics and decides by looking at the ground truth.

## Next steps

1. Re-extract only unconfirmed scoping fields to reduce human review volume
2. Connect a real model through `LLMAdapter` and check that past determinations remain reconstructable after the model version changes (links to forecast note idea 7)
3. Automate the retention check: block a review before it starts if the vendor tool does not retain prompts
4. Unify the audit record format with SGFairLending's `audit.jsonl` and FraudLens's decision export

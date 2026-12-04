"""Synthetic lender AI-use disclosures with injected, labeled defects."""
from __future__ import annotations

import random
from datetime import date, timedelta

SYSTEMS = [
    dict(name="Income Document Reader", vendor="DocuParse Inc. (third-party)", type="Generative AI (large language model)",
         purpose="Extracts income figures from paystubs and W-2s for underwriter review",
         impact="Indirect - outputs reviewed by underwriter"),
    dict(name="Borrower Chat Assistant", vendor="In-house", type="Generative AI (large language model)",
         purpose="Answers borrower questions about application status", impact="None - no role in credit decisions"),
    dict(name="Fraud Risk Score", vendor="RiskSignal LLC (third-party)", type="Machine learning (gradient boosting)",
         purpose="Scores applications for fraud risk and routes high scores to investigators",
         impact="Indirect - routes files for additional review"),
    dict(name="Pricing Recommendation Engine", vendor="In-house", type="Machine learning (regression)",
         purpose="Recommends rate adjustments within pricing policy", impact="Direct - sets offered rate within policy bounds"),
    dict(name="Underwriting Memo Drafter", vendor="WriteWell AI (third-party)", type="Generative AI (large language model)",
         purpose="Drafts underwriting condition memos from file notes", impact="Indirect - underwriter edits and approves memo"),
    dict(name="Servicing Call Summarizer", vendor="In-house", type="Generative AI (large language model)",
         purpose="Summarizes servicing calls for agents", impact="None - no role in credit decisions"),
]
VAGUE = ["Performed periodically as needed", "Reviewed regularly per industry standard", "Handled where appropriate"]
FIELD_CHECK = {"Human Oversight": "AI-02", "Validation": "AI-03", "Fair Lending Testing": "AI-04",
               "Third-Party Oversight": "AI-05", "Record Retention": "AI-06", "Change Management": "AI-07",
               "Incident Process": "AI-08"}


def applies(sysdef: dict) -> dict[str, bool]:
    credit = not sysdef["impact"].startswith("None")
    return {"AI-01": True, "AI-02": credit, "AI-03": True, "AI-04": credit,
            "AI-05": "third-party" in sysdef["vendor"], "AI-06": sysdef["type"].startswith("Generative"),
            "AI-07": True, "AI-08": True}


def clean_fields(s: dict, submitted: date, r: random.Random) -> dict[str, str]:
    recent = lambda: (submitted - timedelta(days=r.randint(20, 300))).isoformat()
    credit, third, gen = not s["impact"].startswith("None"), "third-party" in s["vendor"], s["type"].startswith("Generative")
    return {
        "Vendor": s["vendor"], "Model Type": s["type"], "Purpose": s["purpose"], "Credit Decision Impact": s["impact"],
        "Human Oversight": "Underwriter reviews every output before it is used" if credit else "Agents review outputs; no credit use",
        "Validation": f"Accuracy test on {r.randint(5, 40) * 100:,} files, completed {recent()}",
        "Fair Lending Testing": (f"Disparity analysis by applicant group and census tract, completed {recent()}"
                                 if credit else "Not applicable - no role in credit decisions"),
        "Third-Party Oversight": ("Annual vendor model review and SOC 2 Type II report" if third
                                  else "Not applicable - built in-house"),
        "Record Retention": ("Prompts, outputs and uploaded documents retained 7 years" if gen
                             else "Model inputs, scores and model versions retained 7 years"),
        "Change Management": ("Vendor must give 30 days notice before any model version change" if third
                              else "Model version changes require Model Risk Office approval before release"),
        "Incident Process": "Errors escalated to Model Risk Office within 2 business days",
    }


def defects_for(s: dict) -> list[str]:
    a = applies(s)
    out = [f"{kind}:{f}" for f, chk in FIELD_CHECK.items() if a[chk] for kind in ("missing", "vague")]
    out += ["stale:Validation"] + (["stale:Fair Lending Testing"] if a["AI-04"] else [])
    out += (["partial:Record Retention"] if a["AI-06"] else []) + (["none:Human Oversight"] if a["AI-02"] else [])
    return out


def make_lender(i: int, r: random.Random) -> tuple[dict, dict]:
    lid = f"LND{i:02d}"
    submitted = date(2026, 11, 2) + timedelta(days=r.randint(0, 25))
    systems = r.sample(SYSTEMS, r.randint(3, 5))
    lines = ["LENDER AI USE DISCLOSURE", f"Lender: {lid}", f"Submitted: {submitted.isoformat()}",
             "Contact: Model Risk Office", ""]
    truth = {}
    for idx, s in enumerate(systems, 1):
        fields = clean_fields(s, submitted, r)
        expected = {c: ("PASS" if ok else "N/A") for c, ok in applies(s).items()}
        n_def = r.choices([0, 1, 2], weights=[0.4, 0.4, 0.2])[0]
        for d in r.sample(defects_for(s), n_def):
            kind, f = d.split(":")
            chk = FIELD_CHECK[f]
            if expected[chk] != "PASS":   # one defect per check keeps labels unambiguous
                continue
            if kind == "missing":
                fields.pop(f)
            elif kind == "vague":
                fields[f] = r.choice(VAGUE)
            elif kind == "stale":
                fields[f] = fields[f].rsplit("completed", 1)[0] + \
                    f"completed {(submitted - timedelta(days=r.randint(430, 900))).isoformat()}"
            elif kind == "partial":
                fields[f] = f"Outputs retained {r.choice([1, 2])} years"
            elif kind == "none":
                fields[f] = "None - fully automated"
            expected[chk] = "REVIEW" if kind == "vague" else "GAP"
        lines.append(f"## System {idx}: {s['name']}")
        lines += [f"{k}: {v}" for k, v in fields.items()]
        lines.append("")
        truth.update({f"{lid}-S{idx}-{c}": st for c, st in expected.items()})
    return {"lender": lid, "submitted": submitted.isoformat(), "text": "\n".join(lines)}, truth


def generate(n: int = 10, seed: int = 7) -> tuple[list[dict], dict]:
    r = random.Random(seed)
    docs, truth = [], {}
    for i in range(1, n + 1):
        d, t = make_lender(i, r)
        docs.append(d)
        truth.update(t)
    return docs, truth

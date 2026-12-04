"""Synthetic loan files. Groups are abstract (A/B/C); correlations are deliberate so the
fairness layer has something real to detect: document quality and payroll layout vary by group."""
from __future__ import annotations

import random
from datetime import date, timedelta

from .models import LoanFile, Page, ytd_months

PERIODS = {"weekly": 52, "biweekly": 26, "semimonthly": 24, "monthly": 12}

GROUPS = {
    "A": dict(share=0.50, rural=0.20, variable=0.25, inc_mu=11.25),
    "B": dict(share=0.30, rural=0.35, variable=0.50, inc_mu=11.05),
    "C": dict(share=0.20, rural=0.60, variable=0.30, inc_mu=10.95),
}


def money(x: float) -> str:
    return f"${x:,.2f}"


def _paystub(layout: str, emp: str, pay: date, hire: date, freq: str,
             base: float, var_p: float, ytd_var: float, ytd_gross: float) -> str:
    gross = base + var_p
    if layout == "A":
        return "\n".join([
            "EARNINGS STATEMENT", f"Employer: {emp}",
            f"Pay Date: {pay.isoformat()}", f"Hire Date: {hire.isoformat()}",
            f"Pay Frequency: {freq}",
            f"Base Pay (this period): {money(base)}",
            f"Overtime/Bonus (this period): {money(var_p)}",
            f"Gross Pay (this period): {money(gross)}",
            f"YTD Overtime/Bonus: {money(ytd_var)}",
            f"YTD Gross: {money(ytd_gross)}",
        ])
    return "\n".join([
        "PAY ADVICE", f"Co {emp}",
        f"Check Dt {pay.isoformat()} | Start Dt {hire.isoformat()}",
        f"Freq {freq}",
        f"Regular Earnings {money(base)}",
        f"Premium/Incentive {money(var_p)}",
        f"Total Earnings {money(gross)}",
        f"Premium/Incentive YTD {money(ytd_var)}",
        f"Total YTD {money(ytd_gross)}",
    ])


def _voe(emp: str, year: int, p1: float, p2: float) -> str:
    return "\n".join([
        "VERIFICATION OF EMPLOYMENT", f"Employer: {emp}",
        f"Prior Year Overtime/Bonus ({year - 1}): {money(p1)}",
        f"Two Years Prior Overtime/Bonus ({year - 2}): {money(p2)}",
    ])


def make_loan(i: int, rng: random.Random) -> LoanFile:
    g = rng.choices(list(GROUPS), weights=[v["share"] for v in GROUPS.values()])[0]
    p = GROUPS[g]
    rural = rng.random() < p["rural"]
    has_var = rng.random() < p["variable"]

    app = date(2026, 11, 1) + timedelta(days=rng.randint(0, 29))
    stale = rng.random() < 0.08
    pay = app - timedelta(days=rng.randint(31, 60) if stale else rng.randint(1, 28))
    tenure_m = rng.randint(6, 23) if rng.random() < 0.12 else rng.randint(24, 180)
    hire = app - timedelta(days=int(tenure_m * 30.44))
    freq = rng.choice(list(PERIODS))

    base_annual = round(rng.lognormvariate(p["inc_mu"], 0.35), -2)
    base = round(base_annual / PERIODS[freq], 2)
    m = ytd_months(pay)

    p1 = p2 = ytd_var = 0.0
    if has_var:
        r = rng.random()
        p2 = 0.0 if r < 0.25 else round(base_annual * rng.uniform(0.05, 0.25), 2)
        p1 = 0.0 if r < 0.10 else round((p2 or base_annual * 0.12) * rng.uniform(0.7, 1.3), 2)
        ytd_var = round((p1 or base_annual * 0.10) * rng.uniform(0.6, 1.3) * m / 12, 2)
    var_p = round(ytd_var / m * 12 / PERIODS[freq], 2) if ytd_var else 0.0
    ytd_gross = round(base_annual * m / 12 + ytd_var, 2)

    layout = "B" if rng.random() < (0.7 if has_var else 0.2) else "A"
    quality = "scan" if rng.random() < (0.6 if rural else 0.15) else "digital"
    emp = f"Employer{rng.randint(1, 400):03d}"
    lid = f"L{i:05d}"
    pages = [
        Page(f"{lid}-PS", "paystub", 1,
             _paystub(layout, emp, pay, hire, freq, base, var_p, ytd_var, ytd_gross), quality, layout),
        Page(f"{lid}-VOE", "voe", 1, _voe(emp, app.year, p1, p2), quality, "voe"),
    ]

    approx_income = base_annual / 12 + (p1 + p2) / 24
    obligations = round(approx_income * rng.uniform(0.18, 0.52), 2)
    band = "low" if base_annual < 50_000 else ("moderate" if base_annual < 90_000 else "high")

    return LoanFile(
        loan_id=lid, application_date=app, pages=pages,
        monthly_obligations=obligations,
        credit_score=rng.randint(620, 800),
        reserves_months=round(rng.uniform(0, 12), 1),
        demographics={"group": g, "geo": "rural" if rural else "urban", "income_band": band},
        truth={"pay_date": pay.isoformat(), "hire_date": hire.isoformat(), "pay_frequency": freq,
               "base_pay_period": base, "ytd_variable": ytd_var, "var_prior1": p1, "var_prior2": p2},
    )


def generate(n: int, seed: int = 7) -> list[LoanFile]:
    rng = random.Random(seed)
    return [make_loan(i, rng) for i in range(n)]

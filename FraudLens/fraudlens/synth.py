"""Synthetic multi-lender portfolio with injected fraud rings and benign look-alikes.
Each ring is spread across lenders so that no single lender sees the full pattern."""
from __future__ import annotations

import random
from datetime import date, timedelta

from .models import Loan, Page

LENDERS = [f"LND{i:02d}" for i in range(1, 13)]
STREETS = ["Oak St", "Maple Ave", "Cedar Ln", "Pine Rd", "Elm St", "Birch Way", "Lake Dr", "Hill Rd", "River Rd", "Park Ave"]
TOWNS = [("Riverton", "OH"), ("Fairview", "PA"), ("Lakeside", "MI"), ("Brookfield", "WI"), ("Greenville", "SC"), ("Ashland", "KY")]
ADJ = ["Summit", "Harbor", "Pioneer", "Keystone", "Granite", "Blue Ridge", "Prairie", "Liberty", "Northstar", "Cardinal"]
NOUN = ["Builders", "Dental", "Logistics", "Consulting", "Auto Group", "Landscaping", "Staffing", "Foods", "Electric", "Realty"]
BIG = [("Regional Health System", "(555) 201-0001", "100 Medical Pkwy, Riverton, OH"),
       ("State University", "(555) 201-0002", "1 College Ave, Fairview, PA"),
       ("Midwest Logistics Inc", "(555) 201-0003", "40 Freight Rd, Lakeside, MI"),
       ("County School District", "(555) 201-0004", "12 School St, Brookfield, WI"),
       ("Allied Manufacturing Co", "(555) 201-0005", "800 Industrial Blvd, Greenville, SC"),
       ("First Community Bank", "(555) 201-0006", "5 Main St, Ashland, KY")]


def money(x: float) -> str:
    return f"${x:,.2f}"


class Portfolio:
    def __init__(self, seed: int = 7):
        self.r = random.Random(seed)
        self.loans: list[Loan] = []
        self.queue: list[dict] = []
        self.appraisers = [f"CR-{self.r.randint(10000, 99999)}" for _ in range(120)]

    # ---------- primitives ----------
    def phone(self) -> str:
        r = self.r
        return f"({r.randint(200, 989)}) {r.randint(200, 999)}-{r.randint(0, 9999):04d}"

    def addr(self) -> str:
        t = self.r.choice(TOWNS)
        return f"{self.r.randint(1, 9999)} {self.r.choice(STREETS)}, {t[0]}, {t[1]}"

    def small_employer(self, registry: bool | None = None) -> tuple:
        r = self.r
        name = f"{r.choice(ADJ)} {r.choice(NOUN)} {r.choice(['LLC', 'Inc', 'Co'])}"
        return name, self.phone(), self.addr(), (r.random() < 0.7) if registry is None else registry

    @staticmethod
    def ytd_for(base: float, pay: date) -> float:
        return round(base * 26 / 12 * (pay.month - 1 + pay.day / 30), 2)

    def profile(self, **o) -> dict:
        r = self.r
        emp = (*r.choice(BIG), True) if r.random() < 0.4 else self.small_employer()
        app = date(2026, 1, 15) + timedelta(days=r.randint(0, 300))
        pay = app - timedelta(days=r.randint(3, 25))
        base = round(r.lognormvariate(8.0, 0.35), 2)
        amount = round(r.uniform(150_000, 450_000), -3)
        avm = round(amount / r.uniform(0.7, 0.9), -3)
        p = dict(lender=r.choice(LENDERS), borrower=f"B-{r.getrandbits(24):06x}", bphone=self.phone(),
                 prop=self.addr(), occ="Primary Residence" if r.random() < 0.85 else "Investment Property",
                 amount=amount, employer=emp[0], ephone=emp[1], eaddr=emp[2], registry=emp[3],
                 app_date=app, pay_date=pay, base=base, appraiser=r.choice(self.appraisers),
                 avm=avm, appraised=round(avm * r.gauss(1.0, 0.05), -3), ring=None, ring_type=None)
        p.update(o)
        if "app_date" in o and "pay_date" not in o:
            p["pay_date"] = p["app_date"] - timedelta(days=r.randint(3, 25))
        if "ytd" not in o:
            p["ytd"] = self.ytd_for(p["base"], p["pay_date"])
        return p

    def emit(self, p: dict) -> None:
        self.queue.append(p)

    def _render(self, p: dict) -> None:
        lid = f"LN{len(self.loans):05d}"
        q = "scan" if self.r.random() < 0.2 else "digital"
        app_text = "\n".join([
            "UNIFORM RESIDENTIAL LOAN APPLICATION - SUMMARY", f"Lender: {p['lender']}",
            f"Application Date: {p['app_date'].isoformat()}", f"Borrower ID: {p['borrower']} (tokenized)",
            f"Borrower Phone: {p['bphone']}", f"Subject Property: {p['prop']}",
            f"Occupancy: {p['occ']}", f"Loan Amount: {money(p['amount'])}"])
        stub = "\n".join([
            "EARNINGS STATEMENT", f"Employer: {p['employer']}", f"Employer Phone: {p['ephone']}",
            f"Employer Address: {p['eaddr']}", f"Pay Date: {p['pay_date'].isoformat()}",
            "Pay Frequency: biweekly", f"Base Pay (this period): {money(p['base'])}",
            f"YTD Gross: {money(p['ytd'])}"])
        appr = "\n".join([
            "APPRAISAL REPORT - SUMMARY", f"Appraiser License: {p['appraiser']}",
            f"Subject Property: {p['prop']}", f"Appraised Value: {money(p['appraised'])}",
            f"Effective Date: {(p['app_date'] + timedelta(days=10)).isoformat()}"])
        pages = [Page(f"{lid}-{t}", lid, p["lender"], t, 1, txt, q)
                 for t, txt in (("application", app_text), ("paystub", stub), ("appraisal", appr))]
        self.loans.append(Loan(lid, p["lender"], pages,
                               {"avm_value": p["avm"], "employer_in_registry": p["registry"], "lender": p["lender"]},
                               p["ring"], p["ring_type"]))

    # ---------- scenario ----------
    def build(self, n_background: int = 1400) -> list[Loan]:
        r = self.r
        for _ in range(n_background):
            self.emit(self.profile())

        # Fraud 1: fake employer used across lenders, income inflated
        for k in range(4):
            name = f"{r.choice(ADJ)} Staffing Solutions LLC"
            eph, ead = self.phone(), self.addr()
            lenders = r.sample(LENDERS, r.randint(3, 5))
            for j in range(r.randint(4, 7)):
                base = round(r.lognormvariate(8.0, 0.2) * r.uniform(1.6, 2.2), 2)
                self.emit(self.profile(lender=lenders[j % len(lenders)], employer=name, ephone=eph, eaddr=ead,
                                       registry=False, base=base, ring=f"EMP-{k}", ring_type="fake_employer"))
        # Look-alike: small real employers not in registry, borrowers at several lenders
        for _ in range(9):
            emp = self.small_employer(registry=False)
            lenders = r.sample(LENDERS, 3)
            for j in range(r.choice([3, 3, 4])):
                self.emit(self.profile(lender=lenders[j % 3], employer=emp[0], ephone=emp[1], eaddr=emp[2], registry=False))

        # Fraud 2: occupancy fraud, one borrower claims 3 primary residences at 3 lenders within 4 months
        for k in range(4):
            b, start = f"B-{r.getrandbits(24):06x}", date(2026, 2, 1) + timedelta(days=r.randint(0, 180))
            for j, lender in enumerate(r.sample(LENDERS, 3)):
                self.emit(self.profile(lender=lender, borrower=b, occ="Primary Residence",
                                       app_date=start + timedelta(days=j * r.randint(20, 40)),
                                       ring=f"OCC-{k}", ring_type="occupancy"))
        # Look-alikes: relocation (2 primaries ~8 months apart) and refinance (same property twice)
        for _ in range(12):
            b, start = f"B-{r.getrandbits(24):06x}", date(2026, 1, 20) + timedelta(days=r.randint(0, 60))
            l1, l2 = r.sample(LENDERS, 2)
            self.emit(self.profile(lender=l1, borrower=b, occ="Primary Residence", app_date=start))
            self.emit(self.profile(lender=l2, borrower=b, occ="Primary Residence",
                                   app_date=start + timedelta(days=r.randint(210, 280))))
        for _ in range(12):
            b, prop, start = f"B-{r.getrandbits(24):06x}", self.addr(), date(2026, 1, 20) + timedelta(days=r.randint(0, 120))
            for j, lender in enumerate(r.sample(LENDERS, 2)):
                self.emit(self.profile(lender=lender, borrower=b, prop=prop, occ="Primary Residence",
                                       app_date=start + timedelta(days=j * r.randint(60, 150))))

        # Fraud 3: appraiser inflating values across lenders
        for k in range(2):
            lic = f"CR-{r.randint(10000, 99999)}"
            for _ in range(r.randint(6, 9)):
                p = self.profile(appraiser=lic, ring=f"APR-{k}", ring_type="appraisal")
                p["appraised"] = round(p["avm"] * r.uniform(1.2, 1.4), -3)
                self.emit(p)
        # Look-alike: aggressive but honest appraisers
        for lic in r.sample(self.appraisers, 3):
            for _ in range(12):
                p = self.profile(appraiser=lic)
                p["appraised"] = round(p["avm"] * r.gauss(1.1, 0.05), -3)
                self.emit(p)

        # Fraud 4: one fabricated paystub template reused by different borrowers
        for k in range(3):
            emp = self.small_employer(registry=True)
            pay = date(2026, 3, 1) + timedelta(days=r.randint(0, 150))
            base = round(r.lognormvariate(8.3, 0.2), 2)
            for lender in r.sample(LENDERS, r.randint(3, 5)):
                self.emit(self.profile(lender=lender, employer=emp[0], ephone=emp[1], eaddr=emp[2], registry=True,
                                       app_date=pay + timedelta(days=r.randint(5, 20)), pay_date=pay, base=base,
                                       ring=f"DOC-{k}", ring_type="doc_template"))
        # Look-alike: union pay scale at a large employer gives identical paystubs
        for _ in range(4):
            emp, pay = r.choice(BIG), date(2026, 3, 1) + timedelta(days=r.randint(0, 150))
            base = round(r.lognormvariate(8.0, 0.1), 2)
            for _ in range(3):
                self.emit(self.profile(employer=emp[0], ephone=emp[1], eaddr=emp[2], registry=True,
                                       app_date=pay + timedelta(days=r.randint(5, 20)), pay_date=pay, base=base))

        r.shuffle(self.queue)  # ids carry no hint of injection order
        for p in self.queue:
            self._render(p)
        return self.loans


def generate(seed: int = 7, n_background: int = 1400) -> list[Loan]:
    return Portfolio(seed).build(n_background)

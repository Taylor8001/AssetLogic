"""Regenerate sample_data/sample_assets.csv (fictional company: Riverbend Dental Group).

Deterministic (fixed random seed) so tests and screenshots are reproducible.
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(201)
OUT = Path(__file__).resolve().parent.parent / "sample_data" / "sample_assets.csv"

SPEC = [  # prefix, category, count, model, cost range, warranty years, departments
    ("PC", "Desktop", 14, ["Dell OptiPlex 7010", "HP ProDesk 400 G9", "Lenovo ThinkCentre M70q"], (780, 1150), 3,
     ["Front Office", "Billing", "Clinical", "Administration"]),
    ("LAP", "Laptop", 12, ["Dell Latitude 5440", "Lenovo ThinkPad T14", "HP EliteBook 840"], (1050, 1650), 3,
     ["Administration", "Billing", "Clinical", "Sales"]),
    ("MON", "Monitor", 8, ["Dell P2422H 24in", "LG 27in QHD"], (180, 320), 3, ["Front Office", "Billing", "Clinical"]),
    ("SRV", "Server", 2, ["Dell PowerEdge T350", "HPE ProLiant ML30"], (3400, 5200), 3, ["IT"]),
    ("NET", "Network", 5, ["Cisco Meraki MX68 firewall", "Ubiquiti Switch 24 PoE", "Ubiquiti U6 Access Point"], (300, 1400), 1, ["IT"]),
    ("PRN", "Printer", 4, ["Brother MFC-L8900", "HP LaserJet M507"], (450, 900), 1, ["Front Office", "Billing"]),
    ("TAB", "Tablet", 4, ["iPad 10th gen", "Samsung Galaxy Tab A9"], (330, 520), 1, ["Clinical", "Front Office"]),
]
PEOPLE = ["A. Rivera", "B. Chen", "C. Okafor", "D. Patel", "E. Novak", "F. Haddad", "G. Larsen", "H. Kim",
          "I. Moreau", "J. Alvarez", "K. Singh", "L. Brooks", "M. Tanaka", "N. Osei", "O. Fischer"]


def shift_years(d, years):
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


rows = []
for prefix, cat, count, models, (lo, hi), wy, depts in SPEC:
    for i in range(1, count + 1):
        purchase = date(2018, 6, 1) + timedelta(days=random.randint(0, 365 * 8 + 100))
        purchase = min(purchase, date(2026, 10, 30))
        warranty = shift_years(purchase, wy)
        support = ""
        if cat == "Desktop" and purchase.year <= 2020:
            support = "2025-10-14"  # Windows 10 end of support (public date)
        elif cat == "Server":
            support = shift_years(purchase, 7).isoformat()
        elif cat == "Network":
            support = shift_years(purchase, 6).isoformat()
        status = "Active"
        if prefix == "LAP" and i == 12:
            status = "In Repair"
        if prefix == "PC" and i == 14:
            status = "Retired"
        if prefix == "TAB" and i == 4:
            status = "In Storage"
        rows.append({
            "asset_tag": f"{prefix}-{i:03d}",
            "name": random.choice(models),
            "category": cat,
            "department": random.choice(depts),
            "status": status,
            "purchase_date": purchase.isoformat(),
            "purchase_cost": f"{random.randint(lo, hi)}.00",
            "warranty_end": warranty.isoformat(),
            "support_end": support,
            "assigned_to": random.choice(PEOPLE) if cat in ("Laptop", "Desktop", "Tablet") else "",
            "notes": "",
        })

# A few hand-written cases that make the demo meaningful
for r in rows:
    if r["asset_tag"] == "SRV-001":
        r.update(purchase_date="2018-09-12", warranty_end="2021-09-12", support_end="2025-09-12",
                 notes="Hosts practice-management database")
    if r["asset_tag"] == "LAP-003":
        r.update(purchase_date="2024-02-20", warranty_end="2027-02-20", notes="Extended warranty purchased")
    if r["asset_tag"] == "NET-001":
        r.update(name="Cisco Meraki MX68 firewall", purchase_date="2020-03-02", warranty_end="2021-03-02",
                 support_end="2027-03-31")

OUT.parent.mkdir(exist_ok=True)
with OUT.open("w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(f"Wrote {len(rows)} rows to {OUT}")

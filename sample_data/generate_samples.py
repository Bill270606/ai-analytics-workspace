"""Generate synthetic company sales datasets for testing. Run from the project root:

    python sample_data/generate_samples.py

Creates two companies' files with DIFFERENT column names, and with deliberate
data problems (duplicates, missing values, invalid numbers/dates, negative values,
extra spaces) so the Data Quality page has something to find.
All values are random but reproducible (fixed seed). They are not real business data.
"""

from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
REGIONS = ["North", "South", "Central", "Highlands", "Mekong Delta"]
CATALOG = {
    "Electronics": [("Laptop Pro 14", 1200, 0.78), ("Wireless Mouse", 25, 0.55), ("4K Monitor", 380, 0.72)],
    "Furniture":   [("Office Chair", 210, 0.60), ("Standing Desk", 450, 0.65)],
    "Office":      [("Printer Paper A4", 6, 0.50), ("Gel Pen Box", 4, 0.45), ("Desk Lamp", 35, 0.58)],
    "Software":    [("Antivirus 1Y", 40, 0.20), ("Office Suite 1Y", 99, 0.25)],
}


def make_orders(rng: np.random.Generator, n: int, start: str, months: int) -> pd.DataFrame:
    products = [(cat, name, price, cost_ratio) for cat, items in CATALOG.items()
                for name, price, cost_ratio in items]
    days = pd.date_range(start, periods=months * 30, freq="D")
    rows = []
    for i in range(n):
        cat, name, price, cost_ratio = products[rng.integers(len(products))]
        qty = int(rng.integers(1, 6))
        day = days[rng.integers(len(days))]
        # Seasonal bump at the end of the year, and a dip in the last full month.
        factor = 1.25 if day.month in (11, 12) else 1.0
        unit_price = price * rng.uniform(0.9, 1.1) * factor
        revenue = round(qty * unit_price, 2)
        rows.append({
            "order_id": f"ORD-{10000 + i}",
            "date": day.strftime("%Y-%m-%d"),
            "customer": f"CUST-{rng.integers(1, 400):03d}",
            "product": name,
            "category": cat,
            "region": REGIONS[rng.integers(len(REGIONS))],
            "qty": qty,
            "revenue": revenue,
            "cost": round(revenue * cost_ratio * rng.uniform(0.95, 1.05), 2),
        })
    return pd.DataFrame(rows)


def add_problems(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    df = df.copy().astype({"qty": "object", "revenue": "object"})
    idx = lambda k: rng.choice(df.index, size=k, replace=False)  # noqa: E731
    df.loc[idx(25), "revenue"] = None               # missing revenue
    df.loc[idx(15), "customer"] = None              # missing customer
    df.loc[idx(6), "revenue"] = "#VALUE!"           # invalid number (Excel error)
    df.loc[idx(4), "date"] = "unknown"              # invalid date
    df.loc[idx(8), "qty"] = -1                      # negative quantity (returns entered wrongly)
    df.loc[idx(30), "region"] = df["region"].sample(30, random_state=1).map(lambda r: f" {r} ").values
    duplicates = df.sample(20, random_state=2)      # exact duplicate rows
    return pd.concat([df, duplicates], ignore_index=True)


def main() -> None:
    rng = np.random.default_rng(42)

    # Company A: English column names, CSV.
    a = add_problems(make_orders(rng, 2000, "2025-01-01", 23), rng)
    a = a.rename(columns={"order_id": "Order ID", "date": "Order Date", "customer": "Customer",
                          "product": "Product Name", "category": "Category", "region": "Region",
                          "qty": "Qty", "revenue": "Sales", "cost": "Cost"})
    a.to_csv(OUT / "company_a_sales.csv", index=False)

    # Company B: Vietnamese column names, Excel, no cost column.
    b = make_orders(rng, 800, "2025-06-01", 18).drop(columns=["cost"])
    b = b.rename(columns={"order_id": "Mã đơn hàng", "date": "Ngày đặt hàng", "customer": "Khách hàng",
                          "product": "Sản phẩm", "category": "Danh mục", "region": "Khu vực",
                          "qty": "Số lượng", "revenue": "Doanh thu"})
    b.to_excel(OUT / "company_b_sales.xlsx", index=False)
    print(f"Wrote {len(a)} rows to company_a_sales.csv and {len(b)} rows to company_b_sales.xlsx")


if __name__ == "__main__":
    main()

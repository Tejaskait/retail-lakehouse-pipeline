from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta

from .config import Config
from .logging_utils import get_logger

log = get_logger("generate")

COUNTRIES = ["US", "GB", "DE", "FR", "IN", "CA", "AU", "BR", "JP", "SG"]
CATEGORIES = ["electronics", "home", "fashion", "sports", "beauty", "toys", "books", "grocery"]
STATUSES = ["placed", "paid", "shipped", "delivered", "cancelled", "refunded"]
PAYMENTS = ["card", "paypal", "bank_transfer", "wallet"]
FIRST = ["Ava", "Liam", "Noah", "Emma", "Mia", "Arjun", "Priya", "Lucas", "Sofia", "Yuki", "Omar", "Chloe"]
LAST = ["Smith", "Patel", "Garcia", "Kim", "Muller", "Rossi", "Nguyen", "Brown", "Singh", "Tanaka", "Silva"]


def _write_csv(path, header, rows):
    with open(path, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def generate(cfg: Config) -> None:
    g = cfg.generator
    rng = random.Random(g["seed"])
    start = date.fromisoformat(g["start_date"])
    for sub in ("customers", "products", "orders"):
        (cfg.raw / sub).mkdir(parents=True, exist_ok=True)

    customers = []
    for i in range(1, g["customers"] + 1):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        email = f"{first}.{last}{i}@example.com".lower()
        if rng.random() < 0.02:
            email = email.replace("@", "")
        signup = start - timedelta(days=rng.randint(1, 900))
        customers.append([f"C{i:05d}", f"{first} {last}", email, rng.choice(COUNTRIES).lower() if rng.random() < 0.1 else rng.choice(COUNTRIES), signup.isoformat()])
    header = ["customer_id", "full_name", "email", "country", "signup_date"]
    _write_csv(cfg.raw / "customers" / f"customers_{start:%Y%m%d}.csv", header, customers)

    changed = []
    for row in rng.sample(customers, k=max(1, len(customers) // 20)):
        row = list(row)
        row[3] = rng.choice(COUNTRIES)
        changed.append(row)
    base = len(customers)
    for i in range(base + 1, base + 1 + max(1, base // 20)):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        changed.append([f"C{i:05d}", f"{first} {last}", f"{first}.{last}{i}@example.com".lower(), rng.choice(COUNTRIES), start.isoformat()])
    mid = start + timedelta(days=g["days"] // 2)
    _write_csv(cfg.raw / "customers" / f"customers_{mid:%Y%m%d}.csv", header, changed)
    total_customers = base + max(1, base // 20)

    products = []
    for i in range(1, g["products"] + 1):
        cat = rng.choice(CATEGORIES)
        price = round(rng.uniform(4, 600), 2)
        products.append([f"P{i:04d}", f"{cat.title()} Item {i}", cat, price, round(price * rng.uniform(0.35, 0.8), 2)])
    _write_csv(cfg.raw / "products" / f"products_{start:%Y%m%d}.csv", ["product_id", "product_name", "category", "list_price", "unit_cost"], products)
    price_map = {p[0]: p[3] for p in products}

    order_seq = 1
    previous: list[dict] = []
    for d in range(g["days"]):
        day = start + timedelta(days=d)
        records = []
        for _ in range(g["orders_per_day"]):
            n_items = rng.choices([1, 2, 3, 4], weights=[55, 25, 15, 5])[0]
            items = []
            for pid in rng.sample(sorted(price_map), n_items):
                price = round(price_map[pid] * rng.uniform(0.9, 1.0), 2)
                items.append({"product_id": pid, "quantity": rng.randint(1, 4), "unit_price": price})
            ts = datetime.combine(day, datetime.min.time()) + timedelta(seconds=rng.randint(0, 86399))
            rec = {
                "order_id": f"O{order_seq:08d}",
                "customer_id": f"C{rng.randint(1, total_customers):05d}",
                "order_ts": ts.isoformat(),
                "status": rng.choices(STATUSES, weights=[15, 20, 20, 35, 7, 3])[0],
                "payment_method": rng.choice(PAYMENTS),
                "currency": "USD",
                "items": items,
            }
            order_seq += 1
            roll = rng.random()
            if roll < 0.010:
                rec["customer_id"] = None
            elif roll < 0.020:
                rec["order_ts"] = "not-a-timestamp"
            elif roll < 0.030:
                rec["items"][0]["quantity"] = -rec["items"][0]["quantity"]
            elif roll < 0.035:
                rec["customer_id"] = "C99999"
            elif roll < 0.045:
                rec["status"] = rec["status"].upper() + " "
            records.append(rec)

        for old in rng.sample(previous, k=min(len(previous), g["orders_per_day"] // 20)):
            updated = dict(old)
            updated["status"] = rng.choice(["shipped", "delivered", "cancelled"])
            records.append(updated)
        for rec in rng.sample(records, k=len(records) // 50):
            records.append(dict(rec))

        rng.shuffle(records)
        previous = [r for r in records if r["customer_id"] and r["order_ts"][0] == "2"]
        with open(cfg.raw / "orders" / f"orders_{day.isoformat()}.jsonl", "w") as fh:
            for rec in records:
                fh.write(json.dumps(rec) + "\n")
    log.info("generated raw data in %s", cfg.raw)

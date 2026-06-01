import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parent
PRODUCT = "HYDROGEL_PACK"
HORIZONS = (1, 3, 5, 10, 20, 50)


def load_prices(day: int):
    rows = []
    with (ROOT / f"prices_round_4_day_{day}.csv").open() as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            if row["product"] != PRODUCT:
                continue
            rows.append(
                {
                    "timestamp": int(row["timestamp"]),
                    "mid": float(row["mid_price"]),
                    "bid": int(row["bid_price_1"]),
                    "ask": int(row["ask_price_1"]),
                }
            )
    rows.sort(key=lambda row: row["timestamp"])
    return rows


def load_trades(day: int):
    rows = []
    with (ROOT / f"trades_round_4_day_{day}.csv").open() as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            if row["symbol"] != PRODUCT:
                continue
            rows.append(
                {
                    "day": day,
                    "timestamp": int(row["timestamp"]),
                    "buyer": row["buyer"],
                    "seller": row["seller"],
                    "price": float(row["price"]),
                    "quantity": int(row["quantity"]),
                }
            )
    rows.sort(key=lambda row: row["timestamp"])
    return rows


def future_mid_at(prices, timestamp: int, horizon_steps: int):
    index_by_time = {row["timestamp"]: idx for idx, row in enumerate(prices)}
    idx = index_by_time.get(timestamp)
    if idx is None:
        return None, None
    future_idx = idx + horizon_steps
    if future_idx >= len(prices):
        return prices[idx]["mid"], None
    return prices[idx]["mid"], prices[future_idx]["mid"]


def add_stat(stats, key, day, qty, value):
    bucket = stats[key]
    bucket["count"] += 1
    bucket["qty"] += qty
    bucket["values"].append(value)
    bucket["by_day"][day].append(value)


def summarize(stats, min_count: int, top: int):
    rows = []
    for key, bucket in stats.items():
        if bucket["count"] < min_count:
            continue
        vals = bucket["values"]
        day_means = {
            day: mean(day_vals)
            for day, day_vals in sorted(bucket["by_day"].items())
            if day_vals
        }
        rows.append(
            {
                "key": key,
                "count": bucket["count"],
                "qty": bucket["qty"],
                "mean": mean(vals),
                "day_means": day_means,
                "consistent_signs": len({1 if v > 0 else -1 if v < 0 else 0 for v in day_means.values()}),
            }
        )
    rows.sort(key=lambda row: abs(row["mean"]) * min(row["count"], 100), reverse=True)
    return rows[:top]


def print_rows(title: str, rows):
    print(f"\n{title}")
    print("key | count | qty | mean_signed_return | day_means")
    for row in rows:
        day_bits = ", ".join(f"d{day}:{value:.3f}" for day, value in row["day_means"].items())
        print(f"{row['key']} | {row['count']} | {row['qty']} | {row['mean']:.4f} | {day_bits}")


def main():
    all_trade_count = defaultdict(int)
    side_stats_by_horizon = {
        horizon: defaultdict(lambda: {"count": 0, "qty": 0, "values": [], "by_day": defaultdict(list)})
        for horizon in HORIZONS
    }
    pair_stats_by_horizon = {
        horizon: defaultdict(lambda: {"count": 0, "qty": 0, "values": [], "by_day": defaultdict(list)})
        for horizon in HORIZONS
    }
    raw_pair_counts = defaultdict(int)

    for day in (1, 2, 3):
        prices = load_prices(day)
        trades = load_trades(day)
        print(f"day {day}: {len(prices)} price rows, {len(trades)} hydrogel trades")

        for trade in trades:
            buyer = trade["buyer"]
            seller = trade["seller"]
            qty = trade["quantity"]
            all_trade_count[(buyer, "BUY")] += qty
            all_trade_count[(seller, "SELL")] += qty
            raw_pair_counts[(buyer, seller)] += qty

            for horizon in HORIZONS:
                current_mid, future_mid = future_mid_at(prices, trade["timestamp"], horizon)
                if current_mid is None or future_mid is None:
                    continue
                move = future_mid - current_mid
                add_stat(side_stats_by_horizon[horizon], (buyer, "BUY"), day, qty, move)
                add_stat(side_stats_by_horizon[horizon], (seller, "SELL"), day, qty, -move)
                add_stat(pair_stats_by_horizon[horizon], (buyer, seller), day, qty, move)

    print("\nTop raw side volume")
    for key, qty in sorted(all_trade_count.items(), key=lambda item: item[1], reverse=True)[:20]:
        print(f"{key}: {qty}")

    print("\nTop raw pair volume")
    for key, qty in sorted(raw_pair_counts.items(), key=lambda item: item[1], reverse=True)[:20]:
        print(f"{key}: {qty}")

    for horizon in HORIZONS:
        print_rows(
            f"Side predictive return, horizon={horizon} book steps",
            summarize(side_stats_by_horizon[horizon], min_count=8, top=16),
        )
        print_rows(
            f"Pair future mid move, horizon={horizon} book steps",
            summarize(pair_stats_by_horizon[horizon], min_count=8, top=16),
        )


if __name__ == "__main__":
    main()

import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median


ROOT = Path(__file__).resolve().parent
UNDERLYING = "VELVETFRUIT_EXTRACT"
REFERENCE_PRODUCTS = {
    "VEV_5200": 5200,
    "VEV_5300": 5300,
    "VEV_5400": 5400,
    "VEV_5500": 5500,
}
TRADE_PRODUCTS = {
    "VEV_5200": 5200,
    "VEV_5300": 5300,
}
TTE = 4.0 / 252.0
EDGE = 0.5
RICH_VOL_ADJUSTMENT = {
    "VEV_5200": 0.010,
    "VEV_5300": 0.012,
}


def normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def call_price(underlying: float, strike: float, volatility: float) -> float:
    intrinsic = max(underlying - strike, 0.0)
    if volatility <= 0:
        return intrinsic
    vol_time = volatility * math.sqrt(TTE)
    if vol_time <= 0:
        return intrinsic
    d1 = (math.log(underlying / strike) + 0.5 * volatility * volatility * TTE) / vol_time
    d2 = d1 - vol_time
    return underlying * normal_cdf(d1) - strike * normal_cdf(d2)


def implied_volatility(underlying: float, strike: float, price: float) -> float:
    intrinsic = max(underlying - strike, 0.0)
    if price <= intrinsic + 0.01:
        return 0.0
    low = 0.001
    high = 3.0
    for _ in range(35):
        mid = (low + high) / 2.0
        if call_price(underlying, strike, mid) < price:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def load_day(day: int):
    rows = defaultdict(dict)
    with (ROOT / f"prices_round_4_day_{day}.csv").open() as f:
        for row in csv.DictReader(f, delimiter=";"):
            product = row["product"]
            if product != UNDERLYING and product not in REFERENCE_PRODUCTS:
                continue
            rows[int(row["timestamp"])][product] = {
                "mid": float(row["mid_price"]),
                "bid": int(row["bid_price_1"]),
                "ask": int(row["ask_price_1"]),
            }
    return rows


def signal_events(day: int):
    rows = load_day(day)
    events = []
    for timestamp, snapshot in sorted(rows.items()):
        if UNDERLYING not in snapshot:
            continue
        underlying = snapshot[UNDERLYING]["mid"]
        vols = []
        for product, strike in REFERENCE_PRODUCTS.items():
            if product not in snapshot:
                continue
            mid = snapshot[product]["mid"]
            vol = implied_volatility(underlying, strike, mid)
            if 0.10 <= vol <= 0.60:
                vols.append(vol)
        if len(vols) < 3:
            continue
        vols.sort()
        ref_vol = vols[len(vols) // 2]
        for product, strike in TRADE_PRODUCTS.items():
            if product not in snapshot:
                continue
            fair = call_price(underlying, strike, max(0.01, ref_vol - RICH_VOL_ADJUSTMENT[product]))
            bid = snapshot[product]["bid"]
            if bid > fair + EDGE:
                events.append(
                    {
                        "day": day,
                        "timestamp": timestamp,
                        "product": product,
                        "underlying": underlying,
                        "ref_vol": ref_vol,
                        "bid": bid,
                        "fair": fair,
                        "gap": bid - fair,
                    }
                )
    return events


def bucket(value: float, width: float) -> str:
    low = math.floor(value / width) * width
    high = low + width
    return f"{low:.0f}-{high:.0f}"


def main():
    all_events = []
    for day in (1, 2, 3):
        events = signal_events(day)
        all_events.extend(events)
        print(f"\nDAY {day}: {len(events)} signal timestamps")
        for product in TRADE_PRODUCTS:
            product_events = [event for event in events if event["product"] == product]
            if not product_events:
                print(product, "no signals")
                continue
            print(
                product,
                "count",
                len(product_events),
                "first",
                product_events[0]["timestamp"],
                "last",
                product_events[-1]["timestamp"],
                "underlying_med",
                round(median(event["underlying"] for event in product_events), 2),
                "refvol_med",
                round(median(event["ref_vol"] for event in product_events), 4),
                "gap_med",
                round(median(event["gap"] for event in product_events), 3),
                "gap_mean",
                round(mean(event["gap"] for event in product_events), 3),
            )

        time_counts = defaultdict(int)
        underlying_counts = defaultdict(int)
        vol_counts = defaultdict(int)
        for event in events:
            time_counts[bucket(event["timestamp"], 100_000)] += 1
            underlying_counts[bucket(event["underlying"], 25)] += 1
            vol_counts[bucket(event["ref_vol"] * 10000, 25)] += 1
        print("time buckets", sorted(time_counts.items()))
        print("underlying buckets", sorted(underlying_counts.items()))
        print("ref vol bps buckets", sorted(vol_counts.items()))

    print(f"\nALL EVENTS: {len(all_events)}")


if __name__ == "__main__":
    main()

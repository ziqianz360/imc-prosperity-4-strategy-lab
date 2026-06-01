import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, pstdev


ROOT = Path(__file__).resolve().parent
UNDERLYING = "VELVETFRUIT_EXTRACT"
VOUCHERS = {
    "VEV_4000": 4000,
    "VEV_4500": 4500,
    "VEV_5000": 5000,
    "VEV_5100": 5100,
    "VEV_5200": 5200,
    "VEV_5300": 5300,
    "VEV_5400": 5400,
    "VEV_5500": 5500,
    "VEV_6000": 6000,
    "VEV_6500": 6500,
}
TTE = 4.0 / 252.0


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
    for _ in range(50):
        mid = (low + high) / 2.0
        if call_price(underlying, strike, mid) < price:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def load_day(day: int):
    by_ts = defaultdict(dict)
    with (ROOT / f"prices_round_4_day_{day}.csv").open() as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            product = row["product"]
            if product != UNDERLYING and product not in VOUCHERS:
                continue
            by_ts[int(row["timestamp"])][product] = {
                "mid": float(row["mid_price"]),
                "bid": int(row["bid_price_1"]),
                "ask": int(row["ask_price_1"]),
                "spread": int(row["ask_price_1"]) - int(row["bid_price_1"]),
            }
    return by_ts


def fit_quadratic(points):
    # Least-squares fit y = a + b*x + c*x^2 for small n, without numpy dependency.
    n = len(points)
    sx = sum(x for x, _ in points)
    sx2 = sum(x * x for x, _ in points)
    sx3 = sum(x * x * x for x, _ in points)
    sx4 = sum(x * x * x * x for x, _ in points)
    sy = sum(y for _, y in points)
    sxy = sum(x * y for x, y in points)
    sx2y = sum(x * x * y for x, y in points)
    matrix = [
        [n, sx, sx2, sy],
        [sx, sx2, sx3, sxy],
        [sx2, sx3, sx4, sx2y],
    ]
    for col in range(3):
        pivot = max(range(col, 3), key=lambda row: abs(matrix[row][col]))
        if abs(matrix[pivot][col]) < 1e-12:
            return None
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        scale = matrix[col][col]
        for j in range(col, 4):
            matrix[col][j] /= scale
        for row in range(3):
            if row == col:
                continue
            factor = matrix[row][col]
            for j in range(col, 4):
                matrix[row][j] -= factor * matrix[col][j]
    return matrix[0][3], matrix[1][3], matrix[2][3]


def main():
    residuals = defaultdict(list)
    tv_by_product = defaultdict(list)
    iv_by_product = defaultdict(list)
    spread_by_product = defaultdict(list)
    cheap_counts = defaultdict(int)
    rich_counts = defaultdict(int)

    for day in (1, 2, 3):
        by_ts = load_day(day)
        day_residuals = defaultdict(list)
        for ts, row in by_ts.items():
            if UNDERLYING not in row:
                continue
            underlying = row[UNDERLYING]["mid"]
            points = []
            per_product = {}
            for product, strike in VOUCHERS.items():
                if product not in row:
                    continue
                price = row[product]["mid"]
                intrinsic = max(underlying - strike, 0.0)
                tv_by_product[product].append(price - intrinsic)
                spread_by_product[product].append(row[product]["spread"])
                iv = implied_volatility(underlying, strike, price)
                if 0.05 <= iv <= 1.0:
                    moneyness = math.log(strike / underlying)
                    points.append((moneyness, iv))
                    per_product[product] = (moneyness, iv)
                    iv_by_product[product].append(iv)

            if len(points) < 4:
                continue
            fit = fit_quadratic(points)
            if fit is None:
                continue
            a, b, c = fit
            for product, (moneyness, iv) in per_product.items():
                fitted = a + b * moneyness + c * moneyness * moneyness
                residual = iv - fitted
                residuals[product].append(residual)
                day_residuals[product].append(residual)
                if residual > 0.01:
                    rich_counts[product] += 1
                elif residual < -0.01:
                    cheap_counts[product] += 1

        print(f"\nDAY {day}")
        for product in sorted(day_residuals, key=lambda p: VOUCHERS[p]):
            vals = day_residuals[product]
            if vals:
                print(
                    product,
                    "resid_mean",
                    round(mean(vals), 5),
                    "resid_med",
                    round(median(vals), 5),
                    "resid_std",
                    round(pstdev(vals), 5),
                )

    print("\nOVERALL")
    for product in sorted(VOUCHERS, key=lambda p: VOUCHERS[p]):
        res = residuals[product]
        ivs = iv_by_product[product]
        tvs = tv_by_product[product]
        spreads = spread_by_product[product]
        if not res:
            print(product, "no usable IV residuals", "tv_med", round(median(tvs), 3), "spread_med", round(median(spreads), 3))
            continue
        print(
            product,
            "iv_med",
            round(median(ivs), 4),
            "resid_mean",
            round(mean(res), 5),
            "resid_med",
            round(median(res), 5),
            "resid_std",
            round(pstdev(res), 5),
            "rich_gt_1volpt",
            rich_counts[product],
            "cheap_gt_1volpt",
            cheap_counts[product],
            "tv_med",
            round(median(tvs), 3),
            "spread_med",
            round(median(spreads), 3),
        )


if __name__ == "__main__":
    main()

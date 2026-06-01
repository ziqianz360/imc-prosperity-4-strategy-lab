from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


GROUPS = {
    "GALAXY_SOUNDS": [
        "GALAXY_SOUNDS_DARK_MATTER",
        "GALAXY_SOUNDS_BLACK_HOLES",
        "GALAXY_SOUNDS_PLANETARY_RINGS",
        "GALAXY_SOUNDS_SOLAR_WINDS",
        "GALAXY_SOUNDS_SOLAR_FLAMES",
    ],
    "SLEEP_POD": [
        "SLEEP_POD_SUEDE",
        "SLEEP_POD_LAMB_WOOL",
        "SLEEP_POD_POLYESTER",
        "SLEEP_POD_NYLON",
        "SLEEP_POD_COTTON",
    ],
    "MICROCHIP": [
        "MICROCHIP_CIRCLE",
        "MICROCHIP_OVAL",
        "MICROCHIP_SQUARE",
        "MICROCHIP_RECTANGLE",
        "MICROCHIP_TRIANGLE",
    ],
    "PEBBLES": ["PEBBLES_XS", "PEBBLES_S", "PEBBLES_M", "PEBBLES_L", "PEBBLES_XL"],
    "ROBOT": ["ROBOT_VACUUMING", "ROBOT_MOPPING", "ROBOT_DISHES", "ROBOT_LAUNDRY", "ROBOT_IRONING"],
    "UV_VISOR": ["UV_VISOR_YELLOW", "UV_VISOR_AMBER", "UV_VISOR_ORANGE", "UV_VISOR_RED", "UV_VISOR_MAGENTA"],
    "TRANSLATOR": [
        "TRANSLATOR_SPACE_GRAY",
        "TRANSLATOR_ASTRO_BLACK",
        "TRANSLATOR_ECLIPSE_CHARCOAL",
        "TRANSLATOR_GRAPHITE_MIST",
        "TRANSLATOR_VOID_BLUE",
    ],
    "PANEL": ["PANEL_1X2", "PANEL_2X2", "PANEL_1X4", "PANEL_2X4", "PANEL_4X4"],
    "OXYGEN_SHAKE": [
        "OXYGEN_SHAKE_MORNING_BREATH",
        "OXYGEN_SHAKE_EVENING_BREATH",
        "OXYGEN_SHAKE_MINT",
        "OXYGEN_SHAKE_CHOCOLATE",
        "OXYGEN_SHAKE_GARLIC",
    ],
    "SNACKPACK": [
        "SNACKPACK_CHOCOLATE",
        "SNACKPACK_VANILLA",
        "SNACKPACK_PISTACHIO",
        "SNACKPACK_STRAWBERRY",
        "SNACKPACK_RASPBERRY",
    ],
}


@dataclass(frozen=True)
class BacktestRow:
    product: str
    signal: str
    params: str
    pnl: float
    sharpe: float
    max_drawdown: float
    trades: int
    avg_abs_pos: float


def load_prices(root: Path) -> pd.DataFrame:
    frames = []
    for day in (2, 3, 4):
        path = root / f"prices_round_5_day_{day}.csv"
        frame = pd.read_csv(path, sep=";")
        frame["global_ts"] = (day - 2) * 1_000_000 + frame["timestamp"]
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)
    return data.sort_values(["product", "global_ts"])


def mid_matrix(data: pd.DataFrame) -> pd.DataFrame:
    return data.pivot(index="global_ts", columns="product", values="mid_price").sort_index()


def product_summary(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for product, g in data.groupby("product", sort=True):
        mid = g["mid_price"].astype(float)
        ret = mid.diff()
        spread = g["ask_price_1"].astype(float) - g["bid_price_1"].astype(float)
        rows.append(
            {
                "product": product,
                "group": group_for(product),
                "mean": mid.mean(),
                "std": mid.std(),
                "min": mid.min(),
                "max": mid.max(),
                "range": mid.max() - mid.min(),
                "day2_end": mid[g["day"].eq(2)].iloc[-1],
                "day3_end": mid[g["day"].eq(3)].iloc[-1],
                "day4_end": mid[g["day"].eq(4)].iloc[-1],
                "avg_spread": spread.mean(),
                "ret1_ac": ret.autocorr(lag=1),
                "ret5_ac": ret.autocorr(lag=5),
            }
        )
    return pd.DataFrame(rows)


def group_for(product: str) -> str:
    for group, products in GROUPS.items():
        if product in products:
            return group
    return "UNKNOWN"


def max_drawdown(levels: np.ndarray) -> float:
    if len(levels) == 0:
        return 0.0
    hwm = np.maximum.accumulate(levels)
    return float(np.max(hwm - levels))


def sharpe(day_pnls: list[float]) -> float:
    if len(day_pnls) < 2:
        return float("nan")
    arr = np.asarray(day_pnls, dtype=float)
    sd = arr.std(ddof=1)
    if sd == 0:
        return float("nan")
    return float(arr.mean() / sd)


def simulate_single(
    g: pd.DataFrame,
    fair: pd.Series,
    edge: float,
    max_pos: int = 10,
    trade_size: int = 10,
) -> BacktestRow:
    cash = 0.0
    pos = 0
    pnl_levels = []
    day_pnls = []
    last_day = None
    day_start_pnl = 0.0
    trades = 0
    abs_pos = []
    mid_arr = g["mid_price"].to_numpy(dtype=float)
    day_arr = g["day"].to_numpy(dtype=int)
    ask_prices = g[["ask_price_1", "ask_price_2", "ask_price_3"]].to_numpy(dtype=float)
    ask_volumes = g[["ask_volume_1", "ask_volume_2", "ask_volume_3"]].to_numpy(dtype=float)
    bid_prices = g[["bid_price_1", "bid_price_2", "bid_price_3"]].to_numpy(dtype=float)
    bid_volumes = g[["bid_volume_1", "bid_volume_2", "bid_volume_3"]].to_numpy(dtype=float)
    fair_arr = fair.to_numpy(dtype=float)
    for i, fair_value in enumerate(fair_arr):
        if not math.isfinite(fair_value):
            pnl_levels.append(cash + pos * mid_arr[i])
            abs_pos.append(abs(pos))
            continue
        day = int(day_arr[i])
        if last_day is None:
            last_day = day
        elif day != last_day:
            day_pnls.append(pnl_levels[-1] - day_start_pnl)
            day_start_pnl = pnl_levels[-1]
            last_day = day

        buy_left = max(0, min(trade_size, max_pos - pos))
        for price, volume in zip(ask_prices[i], ask_volumes[i]):
            if not math.isfinite(price) or not math.isfinite(volume):
                continue
            if buy_left <= 0 or price > fair_value - edge:
                break
            qty = int(min(buy_left, volume))
            cash -= price * qty
            pos += qty
            buy_left -= qty
            trades += qty
        sell_left = max(0, min(trade_size, pos + max_pos))
        for price, volume in zip(bid_prices[i], bid_volumes[i]):
            if not math.isfinite(price) or not math.isfinite(volume):
                continue
            if sell_left <= 0 or price < fair_value + edge:
                break
            qty = int(min(sell_left, volume))
            cash += price * qty
            pos -= qty
            sell_left -= qty
            trades += qty

        pnl_levels.append(cash + pos * mid_arr[i])
        abs_pos.append(abs(pos))
    if pnl_levels:
        day_pnls.append(pnl_levels[-1] - day_start_pnl)
    levels = np.asarray(pnl_levels, dtype=float)
    return BacktestRow(
        product=str(g["product"].iloc[0]),
        signal="",
        params="",
        pnl=float(levels[-1]) if len(levels) else 0.0,
        sharpe=sharpe(day_pnls),
        max_drawdown=max_drawdown(levels),
        trades=trades,
        avg_abs_pos=float(np.mean(abs_pos)) if abs_pos else 0.0,
    )


def signal_scan(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for product, g in data.groupby("product", sort=True):
        g = g.sort_values("global_ts").reset_index(drop=True)
        mid = g["mid_price"].astype(float)
        candidates: list[tuple[str, str, pd.Series]] = []
        for window in (50, 200):
            roll = mid.rolling(window, min_periods=window // 2).mean()
            candidates.append(("ewma_revert", f"w={window}", roll))
        for lag in (1, 5, 20):
            candidates.append(("lag_follow", f"lag={lag}", mid.shift(lag)))
            candidates.append(("lag_revert", f"lag={lag}", 2 * mid - mid.shift(lag)))

        for name, params, fair in candidates:
            for edge in (0.0, 1.0, 2.0):
                bt = simulate_single(g, fair, edge=edge, trade_size=10)
                rows.append(
                    {
                        "product": bt.product,
                        "group": group_for(bt.product),
                        "signal": name,
                        "params": params,
                        "edge": edge,
                        "pnl": bt.pnl,
                        "sharpe": bt.sharpe,
                        "max_drawdown": bt.max_drawdown,
                        "trades": bt.trades,
                        "avg_abs_pos": bt.avg_abs_pos,
                    }
                )
    return pd.DataFrame(rows)


def lead_lag_scan(matrix: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for group, products in GROUPS.items():
        group_mid = matrix[products]
        returns = group_mid.diff()
        for src in products:
            for dst in products:
                if src == dst:
                    continue
                for lag in (1, 2, 3, 5, 10, 20, 50, 100):
                    x = returns[src].shift(lag)
                    y = returns[dst]
                    corr = x.corr(y)
                    if math.isfinite(corr):
                        rows.append({"group": group, "src": src, "dst": dst, "lag": lag, "corr": corr})
    return pd.DataFrame(rows)


def print_tables(summary: pd.DataFrame, scan: pd.DataFrame, leadlag: pd.DataFrame) -> None:
    pd.set_option("display.max_rows", 200)
    pd.set_option("display.width", 180)
    print("\n=== Product Summary ===")
    print(summary.sort_values(["group", "product"]).to_string(index=False, float_format=lambda x: f"{x:,.3f}"))
    print("\n=== Best Simple Signal By Product ===")
    idx = scan.groupby("product")["pnl"].idxmax()
    best = scan.loc[idx].sort_values("pnl", ascending=False)
    print(best.to_string(index=False, float_format=lambda x: f"{x:,.3f}"))
    print("\n=== Group Totals From Best Product Signals ===")
    group_best = best.groupby("group").agg(pnl=("pnl", "sum"), avg_sharpe=("sharpe", "mean"), max_dd=("max_drawdown", "sum"))
    print(group_best.sort_values("pnl", ascending=False).to_string(float_format=lambda x: f"{x:,.3f}"))
    print("\n=== Strongest Lead/Lag Return Correlations ===")
    ll = leadlag.assign(abs_corr=leadlag["corr"].abs()).sort_values("abs_corr", ascending=False).head(80)
    print(ll.to_string(index=False, float_format=lambda x: f"{x:,.4f}"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = load_prices(args.root)
    summary = product_summary(data)
    scan = signal_scan(data)
    leadlag = lead_lag_scan(mid_matrix(data))
    print_tables(summary, scan, leadlag)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        summary.to_csv(args.out / "summary.csv", index=False)
        scan.to_csv(args.out / "signal_scan.csv", index=False)
        leadlag.to_csv(args.out / "lead_lag.csv", index=False)


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

from strategy_tuner import (
    ConfigTrader,
    StrategyConfig,
    load_validation_data,
    narrow_data,
    run_backtest_on_data,
)


PRODUCTS = [
    "GALAXY_SOUNDS_DARK_MATTER",
    "GALAXY_SOUNDS_BLACK_HOLES",
    "GALAXY_SOUNDS_PLANETARY_RINGS",
    "GALAXY_SOUNDS_SOLAR_WINDS",
    "GALAXY_SOUNDS_SOLAR_FLAMES",
    "SLEEP_POD_SUEDE",
    "SLEEP_POD_LAMB_WOOL",
    "SLEEP_POD_POLYESTER",
    "SLEEP_POD_NYLON",
    "SLEEP_POD_COTTON",
    "MICROCHIP_CIRCLE",
    "MICROCHIP_OVAL",
    "MICROCHIP_SQUARE",
    "MICROCHIP_RECTANGLE",
    "MICROCHIP_TRIANGLE",
    "PEBBLES_XS",
    "PEBBLES_S",
    "PEBBLES_M",
    "PEBBLES_L",
    "PEBBLES_XL",
    "ROBOT_VACUUMING",
    "ROBOT_MOPPING",
    "ROBOT_DISHES",
    "ROBOT_LAUNDRY",
    "ROBOT_IRONING",
    "UV_VISOR_YELLOW",
    "UV_VISOR_AMBER",
    "UV_VISOR_ORANGE",
    "UV_VISOR_RED",
    "UV_VISOR_MAGENTA",
    "TRANSLATOR_SPACE_GRAY",
    "TRANSLATOR_ASTRO_BLACK",
    "TRANSLATOR_ECLIPSE_CHARCOAL",
    "TRANSLATOR_GRAPHITE_MIST",
    "TRANSLATOR_VOID_BLUE",
    "PANEL_1X2",
    "PANEL_2X2",
    "PANEL_1X4",
    "PANEL_2X4",
    "PANEL_4X4",
    "OXYGEN_SHAKE_MORNING_BREATH",
    "OXYGEN_SHAKE_EVENING_BREATH",
    "OXYGEN_SHAKE_MINT",
    "OXYGEN_SHAKE_CHOCOLATE",
    "OXYGEN_SHAKE_GARLIC",
    "SNACKPACK_CHOCOLATE",
    "SNACKPACK_VANILLA",
    "SNACKPACK_PISTACHIO",
    "SNACKPACK_STRAWBERRY",
    "SNACKPACK_RASPBERRY",
]


def config_grid(
    product: str,
    modes: list[str],
    windows: list[int],
    edges: list[float],
    starts: list[float],
):
    for mode in modes:
        for window in windows:
            for edge in edges:
                for start_frac in starts:
                    yield StrategyConfig(product, window, edge, start_frac, mode)


def parse_csv(raw: str, cast):
    return [cast(part) for part in raw.split(",") if part]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform-root", default="platform_data")
    parser.add_argument("--out", default="research_out/true_sweep.csv")
    parser.add_argument("--platform-cutoff", type=float, default=1000.0)
    parser.add_argument("--top-per-product", type=int, default=8)
    parser.add_argument("--products", nargs="*")
    parser.add_argument("--modes", default="take,passive,hybrid")
    parser.add_argument("--windows", default="50,100,200,500")
    parser.add_argument("--edges", default="5,10,15,25")
    parser.add_argument("--starts", default="0,0.3,0.5,0.7")
    args = parser.parse_args()

    sample_data, platform_data = load_validation_data(args.platform_root)
    if platform_data is None:
        raise RuntimeError("platform data is required for this sweep")

    rows = []
    products = args.products if args.products else PRODUCTS
    modes = parse_csv(args.modes, str)
    windows = parse_csv(args.windows, int)
    edges = parse_csv(args.edges, float)
    starts = parse_csv(args.starts, float)
    for product in products:
        product_platform = narrow_data(platform_data, {product})
        platform_hits = []
        for config in config_grid(product, modes, windows, edges, starts):
            platform_pnl, platform_dd = run_backtest_on_data(ConfigTrader([config]), product_platform)
            if platform_pnl >= args.platform_cutoff:
                platform_hits.append((platform_pnl, platform_dd, config))
        platform_hits.sort(key=lambda item: item[0], reverse=True)

        product_samples = [narrow_data(data, {product}) for data in sample_data]
        for platform_pnl, platform_dd, config in platform_hits[: args.top_per_product]:
            sample_runs = [
                run_backtest_on_data(ConfigTrader([config]), data)
                for data in product_samples
            ]
            sample_pnls = [pnl for pnl, _ in sample_runs]
            sample_dd = max(dd for _, dd in sample_runs)
            rows.append(
                {
                    "product": config.product,
                    "mode": config.mode,
                    "window": config.window,
                    "edge": config.edge,
                    "start_frac": config.start_frac,
                    "sample_total": sum(sample_pnls),
                    "sample_min": min(sample_pnls),
                    "sample_day2": sample_pnls[0],
                    "sample_day3": sample_pnls[1],
                    "sample_day4": sample_pnls[2],
                    "platform": platform_pnl,
                    "max_dd": max(platform_dd, sample_dd),
                }
            )
        print(product, len(platform_hits), flush=True)

    rows.sort(
        key=lambda row: (
            row["platform"] >= args.platform_cutoff,
            row["sample_min"] >= -2500,
            row["sample_total"],
            row["platform"],
            -row["max_dd"],
        ),
        reverse=True,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()

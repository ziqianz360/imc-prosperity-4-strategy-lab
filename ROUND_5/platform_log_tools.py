from __future__ import annotations

import argparse
import io
import json
import zipfile
from pathlib import Path

import pandas as pd


def read_bundle(path: Path) -> dict:
    with zipfile.ZipFile(path) as archive:
        log_name = next(name for name in archive.namelist() if name.endswith(".log"))
        return json.loads(archive.read(log_name))


def activities_frame(bundle: dict) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(bundle["activitiesLog"]), sep=";")


def trades_frame(bundle: dict) -> pd.DataFrame:
    trades = bundle.get("tradeHistory", [])
    columns = ["timestamp", "buyer", "seller", "symbol", "currency", "price", "quantity"]
    if not trades:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(trades)
    for col in columns:
        if col not in frame.columns:
            frame[col] = ""
    return frame[columns]


def summarize(bundle: dict) -> None:
    activities = activities_frame(bundle)
    trades = trades_frame(bundle)
    print("Platform bundle summary")
    print(f"  submissionId: {bundle.get('submissionId', 'n/a')}")
    print(f"  activities rows: {len(activities):,}")
    print(f"  products: {activities['product'].nunique():,}")
    print(f"  timestamps: {activities['timestamp'].nunique():,}")
    print(f"  timestamp range: {activities['timestamp'].min():,}..{activities['timestamp'].max():,}")
    print(f"  market trades: {len(trades):,}")

    final = activities.sort_values(["timestamp", "product"]).groupby("product")["profit_and_loss"].last()
    nonzero = final[final != 0].sort_values()
    if len(nonzero) == 0:
        print("  final product PnL: all zero")
    else:
        print("  nonzero final product PnL:")
        print(nonzero.to_string())


def export_backtester_data(bundle: dict, out_root: Path, day: int) -> None:
    round_dir = out_root / "round5"
    round_dir.mkdir(parents=True, exist_ok=True)

    activities = activities_frame(bundle)
    int_columns = [
        "day",
        "timestamp",
        "bid_price_1",
        "bid_volume_1",
        "bid_price_2",
        "bid_volume_2",
        "bid_price_3",
        "bid_volume_3",
        "ask_price_1",
        "ask_volume_1",
        "ask_price_2",
        "ask_volume_2",
        "ask_price_3",
        "ask_volume_3",
    ]
    for col in int_columns:
        if col in activities.columns:
            activities[col] = activities[col].apply(lambda x: "" if pd.isna(x) else str(int(float(x))))
    activities.to_csv(round_dir / f"prices_round_5_day_{day}.csv", sep=";", index=False)

    trades = trades_frame(bundle)
    for col in ("timestamp", "quantity"):
        if col in trades.columns:
            trades[col] = trades[col].apply(lambda x: "" if pd.isna(x) else str(int(float(x))))
    trades.to_csv(round_dir / f"trades_round_5_day_{day}.csv", sep=";", index=False)

    print(f"Exported platform data to {round_dir}")
    print(f"  prices_round_5_day_{day}.csv rows: {len(activities):,}")
    print(f"  trades_round_5_day_{day}.csv rows: {len(trades):,}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("zip_path", type=Path)
    parser.add_argument("--out", type=Path, default=Path("platform_data"))
    parser.add_argument("--day", type=int, default=99)
    parser.add_argument("--no-export", action="store_true")
    args = parser.parse_args()

    bundle = read_bundle(args.zip_path)
    summarize(bundle)
    if not args.no_export:
        export_backtester_data(bundle, args.out, args.day)


if __name__ == "__main__":
    main()

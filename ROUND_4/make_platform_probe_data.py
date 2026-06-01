from pathlib import Path
import argparse
import csv


DEFAULT_MAX_TIMESTAMP = 99_900


def copy_until_timestamp(source: Path, destination: Path, max_timestamp: int) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows_written = 0

    with source.open("r", encoding="utf-8", newline="") as src, destination.open(
        "w", encoding="utf-8", newline=""
    ) as dst:
        reader = csv.DictReader(src, delimiter=";")
        if reader.fieldnames is None:
            raise ValueError(f"{source} has no header")

        writer = csv.DictWriter(dst, fieldnames=reader.fieldnames, delimiter=";")
        writer.writeheader()

        for row in reader:
            if int(row["timestamp"]) <= max_timestamp:
                writer.writerow(row)
                rows_written += 1

    return rows_written


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a truncated Round 4 Day 3 data folder approximating the platform's 1,000-step test."
    )
    parser.add_argument("--round", dest="round_num", type=int, default=4)
    parser.add_argument("--day", dest="day_num", type=int, default=3)
    parser.add_argument("--max-timestamp", type=int, default=DEFAULT_MAX_TIMESTAMP)
    parser.add_argument("--out", type=Path, default=Path("platform_probe_data"))
    args = parser.parse_args()

    round_dir = args.out / f"round{args.round_num}"
    price_name = f"prices_round_{args.round_num}_day_{args.day_num}.csv"
    trade_name = f"trades_round_{args.round_num}_day_{args.day_num}.csv"

    price_rows = copy_until_timestamp(Path(price_name), round_dir / price_name, args.max_timestamp)
    trade_rows = copy_until_timestamp(Path(trade_name), round_dir / trade_name, args.max_timestamp)

    print(f"Wrote {price_rows} price rows to {round_dir / price_name}")
    print(f"Wrote {trade_rows} trade rows to {round_dir / trade_name}")
    print()
    print("Run:")
    print(
        "conda run -n mac_tf prosperity4btest cli round4_hydrogel.py "
        f"{args.round_num}-{args.day_num} --data {args.out} --no-progress --no-out --original-timestamps"
    )


if __name__ == "__main__":
    main()

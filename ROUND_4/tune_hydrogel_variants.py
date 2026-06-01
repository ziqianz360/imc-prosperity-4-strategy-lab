import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parent
BASE_STRATEGY = ROOT / "round4_hydrogel.py"


def replace_constant(source: str, name: str, value) -> str:
    if isinstance(value, str):
        rendered = value
    elif isinstance(value, float):
        rendered = repr(float(value))
    else:
        rendered = repr(value)
    pattern = rf"^{name} = .*$"
    updated, count = re.subn(pattern, f"{name} = {rendered}", source, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Could not replace {name}")
    return updated


def apply_variant(source: str, variant: dict) -> str:
    updated = source
    for name, value in variant.get("constants", {}).items():
        updated = replace_constant(updated, name, value)

    if variant.get("ema_fair_weight") is not None:
        weight = variant["ema_fair_weight"]
        old = (
            "fair = self.effective_fair(position, mark_shift)\n"
            "        remaining_take = self.max_take_per_iter(state.timestamp)"
        )
        new = (
            "fair = self.effective_fair(position, mark_shift)\n"
            f"        if local_mid is not None and state.timestamp < LOCAL_FILTER_TIMESTAMP:\n"
            f"            fair = fair * {1.0 - weight:.6f} + local_mid * {weight:.6f}\n"
            "        remaining_take = self.max_take_per_iter(state.timestamp)"
        )
        if old not in updated:
            raise ValueError("Could not patch EMA fair weight")
        updated = updated.replace(old, new)

    if variant.get("exit_to_ema"):
        old = (
            "if local_mid is None or timestamp >= LOCAL_FILTER_TIMESTAMP:\n"
            "            return True\n"
            "        if side == \"BUY\":\n"
            "            return price < local_mid - LOCAL_ENTRY_EDGE\n"
            "        return price > local_mid + LOCAL_ENTRY_EDGE"
        )
        new = (
            "if local_mid is None or timestamp >= LOCAL_FILTER_TIMESTAMP:\n"
            "            return True\n"
            "        if side == \"BUY\":\n"
            "            return price < local_mid - LOCAL_ENTRY_EDGE or price < BASE_FAIR - EDGE\n"
            "        return price > local_mid + LOCAL_ENTRY_EDGE or price > BASE_FAIR + EDGE"
        )
        if old not in updated:
            raise ValueError("Could not patch exit-to-EMA filter")
        updated = updated.replace(old, new)

    if variant.get("passive_quote") is not None:
        quote_edge = variant["passive_quote"]["edge"]
        quote_size = variant["passive_quote"]["size"]
        old = "        return orders\n\n\nclass Trader:"
        new = (
            "        if remaining_take > 0 and order_depth.buy_orders and order_depth.sell_orders:\n"
            "            best_bid = max(order_depth.buy_orders)\n"
            "            best_ask = min(order_depth.sell_orders)\n"
            f"            passive_size = min(remaining_take, {quote_size})\n"
            "            if best_ask - best_bid > 2:\n"
            f"                buy_price = min(best_bid + 1, int(fair - {quote_edge}))\n"
            "                buy_room = active_limit - working_position\n"
            "                buy_qty = min(passive_size, buy_room)\n"
            "                if buy_qty > 0 and buy_price < best_ask:\n"
            "                    orders.append(Order(PRODUCT, buy_price, buy_qty))\n"
            f"                sell_price = max(best_ask - 1, int(fair + {quote_edge}))\n"
            "                sell_room = active_limit + working_position\n"
            "                sell_qty = min(passive_size, sell_room)\n"
            "                if sell_qty > 0 and sell_price > best_bid:\n"
            "                    orders.append(Order(PRODUCT, sell_price, -sell_qty))\n"
            "\n"
            "        return orders\n\n\nclass Trader:"
        )
        if old not in updated:
            raise ValueError("Could not patch passive quoting")
        updated = updated.replace(old, new)

    if variant.get("mark_weights") is not None:
        weights = variant["mark_weights"]
        replacements = {
            "signal += 0.5 * qty": f"signal += {weights['m14_buy']} * qty",
            "signal -= 0.5 * qty": f"signal += {weights['m38_buy']} * qty",
            "signal -= 1.0 * qty": f"signal += {weights['m22_buy']} * qty",
            "signal += 1.0 * qty": f"signal += {weights['m22_sell']} * qty",
        }
        for old, new in replacements.items():
            if old not in updated:
                raise ValueError(f"Could not patch mark weight: {old}")
            updated = updated.replace(old, new, 1)

    return updated


def safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", name)


def run_backtest(strategy_path: Path, probe: bool, no_counterparty: bool) -> Tuple[int, str]:
    if probe:
        cmd = [
            "conda",
            "run",
            "-n",
            "mac_tf",
            "prosperity4btest",
            "cli",
            str(strategy_path),
            "4-3",
            "--data",
            "platform_probe_data",
            "--no-progress",
            "--no-out",
            "--original-timestamps",
        ]
    else:
        cmd = [
            "conda",
            "run",
            "-n",
            "mac_tf",
            "prosperity4btest",
            "cli",
            str(strategy_path),
            "4",
            "--merge-pnl",
            "--no-progress",
            "--no-out",
        ]
    if no_counterparty:
        cmd.append("--no-counterparty-info")

    completed = subprocess.run(
        cmd,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    output = completed.stdout
    if completed.returncode != 0:
        return -10**18, output

    matches = re.findall(r"Total profit:\s*([-0-9,]+)", output)
    if not matches:
        return -10**18, output
    return int(matches[-1].replace(",", "")), output


def broad_variants() -> List[Dict]:
    variants = [
        {"name": "baseline", "constants": {}},
    ]

    for base in (10006.0, 10008.0, 10010.0, 10012.0, 10014.0):
        for edge in (9.0, 10.0, 11.0, 12.0, 13.0):
            variants.append(
                {
                    "name": f"fair{base:.0f}_edge{edge:.0f}",
                    "constants": {"BASE_FAIR": base, "EDGE": edge},
                }
            )

    for early_cap in (5, 8, 10, 15):
        for local_edge in (0.5, 1.0, 1.5, 2.0):
            variants.append(
                {
                    "name": f"earlycap{early_cap}_local{local_edge}",
                    "constants": {
                        "EARLY_MAX_TAKE_PER_ITER": early_cap,
                        "LOCAL_ENTRY_EDGE": local_edge,
                    },
                }
            )

    for risk_ts in (50_000, 75_000, 100_000, 125_000, 150_000):
        variants.append(
            {
                "name": f"filter_until{risk_ts}",
                "constants": {
                    "MID_RISK_TIMESTAMP": risk_ts,
                    "LOCAL_FILTER_TIMESTAMP": risk_ts,
                },
            }
        )

    for weight in (0.05, 0.10, 0.20, 0.35):
        variants.append(
            {
                "name": f"early_ema_fair{weight}",
                "constants": {},
                "ema_fair_weight": weight,
            }
        )

    for mark_weight in (0.0, 0.03, 0.05, 0.08, 0.10):
        variants.append(
            {
                "name": f"mark{mark_weight}",
                "constants": {"MARK_SIGNAL_TO_TICKS": mark_weight},
            }
        )

    return variants


def focused_variants() -> List[Dict]:
    variants = [
        {"name": "baseline", "constants": {}},
    ]

    for base in (10002.0, 10004.0, 10006.0, 10008.0, 10010.0):
        for edge in (10.0, 11.0, 12.0, 13.0, 14.0, 15.0):
            variants.append(
                {
                    "name": f"fair{base:.0f}_edge{edge:.0f}",
                    "constants": {"BASE_FAIR": base, "EDGE": edge},
                }
            )

    for skew in (0.0, 0.015, 0.03, 0.045, 0.06, 0.08):
        variants.append(
            {
                "name": f"fair10006_edge12_skew{skew}",
                "constants": {
                    "BASE_FAIR": 10006.0,
                    "EDGE": 12.0,
                    "INVENTORY_SKEW": skew,
                },
            }
        )

    for mark_weight in (0.0, 0.03, 0.05, 0.08, 0.10, 0.15):
        variants.append(
            {
                "name": f"fair10006_edge12_mark{mark_weight}",
                "constants": {
                    "BASE_FAIR": 10006.0,
                    "EDGE": 12.0,
                    "MARK_SIGNAL_TO_TICKS": mark_weight,
                },
            }
        )

    for filter_until in (50_000, 75_000, 100_000, 125_000):
        variants.append(
            {
                "name": f"fair10006_edge12_filter{filter_until}",
                "constants": {
                    "BASE_FAIR": 10006.0,
                    "EDGE": 12.0,
                    "MID_RISK_TIMESTAMP": filter_until,
                    "LOCAL_FILTER_TIMESTAMP": filter_until,
                },
            }
        )

    for max_take in (30, 40, 50, 60, 80):
        variants.append(
            {
                "name": f"fair10006_edge12_take{max_take}",
                "constants": {
                    "BASE_FAIR": 10006.0,
                    "EDGE": 12.0,
                    "MAX_TAKE_PER_ITER": max_take,
                },
            }
        )

    return variants


def experimental_variants() -> List[Dict]:
    variants = [
        {"name": "baseline", "constants": {}},
        {
            "name": "fair10006_edge12",
            "constants": {"BASE_FAIR": 10006.0, "EDGE": 12.0},
        },
    ]

    for size in (5, 10, 20):
        for edge in (1, 2, 4, 6):
            variants.append(
                {
                    "name": f"passive_size{size}_edge{edge}",
                    "constants": {"BASE_FAIR": 10006.0, "EDGE": 12.0},
                    "passive_quote": {"size": size, "edge": edge},
                }
            )

    for weight in (0.05, 0.10, 0.20, 0.35):
        variants.append(
            {
                "name": f"fair10006_edge12_ema{weight}",
                "constants": {"BASE_FAIR": 10006.0, "EDGE": 12.0},
                "ema_fair_weight": weight,
            }
        )

    variants.append(
        {
            "name": "fair10006_edge12_exit_to_ema",
            "constants": {"BASE_FAIR": 10006.0, "EDGE": 12.0},
            "exit_to_ema": True,
        }
    )

    return variants


def ema_zoom_variants() -> List[Dict]:
    variants = [
        {"name": "baseline", "constants": {}},
        {
            "name": "fair10006_edge12",
            "constants": {"BASE_FAIR": 10006.0, "EDGE": 12.0},
        },
    ]
    for base, edge in ((10006.0, 12.0), (10006.0, 13.0), (10008.0, 12.0), (10008.0, 11.0)):
        for weight in (0.12, 0.16, 0.20, 0.24, 0.28, 0.32):
            variants.append(
                {
                    "name": f"fair{base:.0f}_edge{edge:.0f}_ema{weight}",
                    "constants": {"BASE_FAIR": base, "EDGE": edge},
                    "ema_fair_weight": weight,
                }
            )
    return variants


def mark_zoom_variants() -> List[Dict]:
    variants = [
        {"name": "baseline", "constants": {}},
    ]

    for decay in (0.75, 0.85, 0.92, 0.96, 0.98):
        for ticks in (0.0, 0.03, 0.05, 0.08, 0.10, 0.15):
            variants.append(
                {
                    "name": f"decay{decay}_ticks{ticks}",
                    "constants": {
                        "MARK_SIGNAL_DECAY": decay,
                        "MARK_SIGNAL_TO_TICKS": ticks,
                    },
                }
            )

    weight_sets = {
        "current": {"m14_buy": 0.5, "m38_buy": -0.5, "m22_buy": -1.0, "m22_sell": 1.0},
        "asym_a": {"m14_buy": 0.25, "m38_buy": -1.0, "m22_buy": -2.0, "m22_sell": 0.5},
        "asym_b": {"m14_buy": 0.10, "m38_buy": -1.0, "m22_buy": -2.0, "m22_sell": 0.0},
        "asym_c": {"m14_buy": 0.35, "m38_buy": -0.8, "m22_buy": -1.5, "m22_sell": 0.5},
        "mark22_only": {"m14_buy": 0.0, "m38_buy": 0.0, "m22_buy": -2.0, "m22_sell": 0.0},
        "pair_only": {"m14_buy": 0.25, "m38_buy": -1.0, "m22_buy": 0.0, "m22_sell": 0.0},
        "bear_only": {"m14_buy": 0.0, "m38_buy": -1.0, "m22_buy": -2.0, "m22_sell": 0.0},
    }
    for name, weights in weight_sets.items():
        for decay in (0.85, 0.92, 0.96):
            for ticks in (0.03, 0.05, 0.08, 0.10):
                variants.append(
                    {
                        "name": f"{name}_decay{decay}_ticks{ticks}",
                        "constants": {
                            "MARK_SIGNAL_DECAY": decay,
                            "MARK_SIGNAL_TO_TICKS": ticks,
                        },
                        "mark_weights": weights,
                    }
                )

    return variants


def mark_targeted_variants() -> List[Dict]:
    variants = [
        {"name": "baseline", "constants": {}},
        {"name": "no_mark", "constants": {"MARK_SIGNAL_TO_TICKS": 0.0}},
    ]
    current = {"m14_buy": 0.5, "m38_buy": -0.5, "m22_buy": -1.0, "m22_sell": 1.0}
    bearish = {"m14_buy": 0.10, "m38_buy": -1.0, "m22_buy": -2.0, "m22_sell": 0.0}
    mark22_only = {"m14_buy": 0.0, "m38_buy": 0.0, "m22_buy": -2.0, "m22_sell": 0.0}
    pair_bearish = {"m14_buy": 0.10, "m38_buy": -1.0, "m22_buy": 0.0, "m22_sell": 0.0}

    for name, weights in (
        ("current", current),
        ("bearish", bearish),
        ("mark22_only", mark22_only),
        ("pair_bearish", pair_bearish),
    ):
        for decay, ticks in (
            (0.85, 0.05),
            (0.92, 0.05),
            (0.96, 0.05),
            (0.92, 0.08),
            (0.96, 0.08),
        ):
            variants.append(
                {
                    "name": f"{name}_decay{decay}_ticks{ticks}",
                    "constants": {
                        "MARK_SIGNAL_DECAY": decay,
                        "MARK_SIGNAL_TO_TICKS": ticks,
                    },
                    "mark_weights": weights,
                }
            )
    return variants


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--full", action="store_true", help="Run full merged backtest for all variants")
    parser.add_argument(
        "--preset",
        choices=("broad", "focused", "experimental", "ema_zoom", "mark_zoom", "mark_targeted"),
        default="broad",
    )
    args = parser.parse_args()

    source = BASE_STRATEGY.read_text()
    rows = []
    if args.preset == "focused":
        variants = focused_variants()
    elif args.preset == "experimental":
        variants = experimental_variants()
    elif args.preset == "ema_zoom":
        variants = ema_zoom_variants()
    elif args.preset == "mark_zoom":
        variants = mark_zoom_variants()
    elif args.preset == "mark_targeted":
        variants = mark_targeted_variants()
    else:
        variants = broad_variants()

    with tempfile.TemporaryDirectory(prefix="hydrogel_tune_") as tmp:
        tmp_path = Path(tmp)
        for variant in variants:
            strategy = tmp_path / f"{safe_filename(variant['name'])}.py"
            strategy.write_text(apply_variant(source, variant))
            probe_pnl, probe_output = run_backtest(strategy, probe=True, no_counterparty=False)
            full_pnl = None
            no_cp_pnl = None
            if args.full:
                full_pnl, _ = run_backtest(strategy, probe=False, no_counterparty=False)
                no_cp_pnl, _ = run_backtest(strategy, probe=False, no_counterparty=True)
            rows.append(
                {
                    "name": variant["name"],
                    "probe": probe_pnl,
                    "full": full_pnl,
                    "no_cp": no_cp_pnl,
                    "output": probe_output,
                }
            )

    key = (lambda row: row["full"]) if args.full else (lambda row: row["probe"])
    rows.sort(key=key, reverse=True)
    print("name,probe,full,no_counterparty")
    for row in rows[: args.top]:
        print(f"{row['name']},{row['probe']},{row['full']},{row['no_cp']}")


if __name__ == "__main__":
    main()

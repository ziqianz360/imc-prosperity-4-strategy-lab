import argparse
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parent
BASE = ROOT / "round4_candidate_vouchers.py"


def replace_block(source: str, name: str, value: str) -> str:
    pattern = rf"{name} = \{{.*?\n\}}"
    updated, count = re.subn(pattern, f"{name} = {value}", source, flags=re.DOTALL)
    if count != 1:
        raise ValueError(f"Could not replace {name}")
    return updated


def replace_constant(source: str, name: str, value) -> str:
    updated, count = re.subn(rf"^{name} = .*$", f"{name} = {repr(value)}", source, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Could not replace {name}")
    return updated


def dict_literal(items: Dict[str, float]) -> str:
    parts = ["{"]
    for key, value in items.items():
        rendered = repr(value)
        parts.append(f'    "{key}": {rendered},')
    parts.append("}")
    return "\n".join(parts)


def apply_variant(source: str, variant: Dict) -> str:
    updated = "import sys\nsys.path.append(%r)\n" % str(ROOT) + source
    products = variant["products"]
    strikes = {"VEV_5200": 5200, "VEV_5300": 5300}
    updated = replace_block(updated, "TRADE_OPTION_PRODUCTS", dict_literal({p: strikes[p] for p in products}))
    updated = replace_block(updated, "RICH_VOL_ADJUSTMENT", dict_literal(variant["adjustments"]))
    updated = replace_block(updated, "OPTION_PRICE_EDGE", dict_literal(variant["edges"]))
    updated = replace_constant(updated, "OPTION_MAX_TAKE_PER_ITER", variant["take"])
    return updated


def run_backtest(path: Path, probe: bool) -> Tuple[int, str]:
    if probe:
        cmd = [
            "conda", "run", "-n", "mac_tf", "prosperity4btest", "cli", str(path),
            "4-3", "--data", "platform_probe_data", "--no-progress", "--no-out", "--original-timestamps",
        ]
    else:
        cmd = [
            "conda", "run", "-n", "mac_tf", "prosperity4btest", "cli", str(path),
            "4", "--merge-pnl", "--no-progress", "--no-out",
        ]
    done = subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if done.returncode != 0:
        return -10**18, done.stdout
    matches = re.findall(r"Total profit:\s*([-0-9,]+)", done.stdout)
    if not matches:
        return -10**18, done.stdout
    return int(matches[-1].replace(",", "")), done.stdout


def variants() -> List[Dict]:
    rows = []
    candidates = [
        (("VEV_5200",), 0.004, 0.004, 0.5, 4),
        (("VEV_5200",), 0.006, 0.006, 0.5, 4),
        (("VEV_5200",), 0.008, 0.009, 0.5, 4),
        (("VEV_5300",), 0.004, 0.004, 0.5, 4),
        (("VEV_5300",), 0.006, 0.006, 0.5, 4),
        (("VEV_5300",), 0.008, 0.009, 0.5, 4),
        (("VEV_5200", "VEV_5300"), 0.004, 0.004, 0.5, 4),
        (("VEV_5200", "VEV_5300"), 0.006, 0.006, 0.5, 4),
        (("VEV_5200", "VEV_5300"), 0.008, 0.009, 0.5, 4),
        (("VEV_5200", "VEV_5300"), 0.008, 0.009, 1.0, 4),
        (("VEV_5200", "VEV_5300"), 0.008, 0.009, 0.5, 8),
        (("VEV_5200", "VEV_5300"), 0.010, 0.012, 0.5, 4),
    ]
    for products, adj52, adj53, edge, take in candidates:
        adjustments = {"VEV_5200": adj52, "VEV_5300": adj53}
        edges = {"VEV_5200": edge, "VEV_5300": edge}
        name = "p%s_a52%.3f_a53%.3f_e%.1f_t%d" % (
            "-".join(p[-4:] for p in products), adj52, adj53, edge, take
        )
        rows.append(
            {
                "name": name,
                "products": products,
                "adjustments": adjustments,
                "edges": edges,
                "take": take,
            }
        )
    return rows


def safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", name)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=30)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    source = BASE.read_text()
    results = []
    with tempfile.TemporaryDirectory(prefix="voucher_tune_") as tmp:
        tmp_path = Path(tmp)
        for variant in variants():
            path = tmp_path / f"{safe_name(variant['name'])}.py"
            path.write_text(apply_variant(source, variant))
            probe, _ = run_backtest(path, probe=True)
            full = None
            if args.full:
                full, _ = run_backtest(path, probe=False)
            results.append({"name": variant["name"], "probe": probe, "full": full})
    results.sort(key=lambda row: row["full"] if args.full else row["probe"], reverse=True)
    print("name,probe,full")
    for row in results[: args.top]:
        print(f"{row['name']},{row['probe']},{row['full']}")


if __name__ == "__main__":
    main()

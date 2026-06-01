import argparse
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parent
BASE_STRATEGY = ROOT / "round4_candidate_all.py"


def replace_constant(source: str, name: str, value) -> str:
    rendered = repr(float(value)) if isinstance(value, float) else repr(value)
    updated, count = re.subn(rf"^{name} = .*$", f"{name} = {rendered}", source, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Could not replace {name}")
    return updated


def apply_variant(source: str, variant: Dict) -> str:
    updated = f"import sys\nsys.path.append({str(ROOT)!r})\n" + source
    for name, value in variant.get("constants", {}).items():
        updated = replace_constant(updated, name, value)
    return updated


def safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", name)


def run_backtest(strategy_path: Path, probe: bool) -> Tuple[int, str]:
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


def variants() -> List[Dict]:
    rows = [{"name": "baseline", "constants": {}}]
    for fair in (5242.0, 5245.0, 5248.0, 5251.0, 5254.0):
        for edge in (4.0, 5.0, 6.0, 7.0, 8.0):
            rows.append(
                {
                    "name": f"fair{fair:.0f}_edge{edge:.0f}",
                    "constants": {
                        "VELVET_BASE_FAIR": fair,
                        "VELVET_EDGE": edge,
                    },
                }
            )
    for skew in (0.0, 0.02, 0.04, 0.06, 0.08):
        rows.append(
            {
                "name": f"fair5248_edge6_skew{skew}",
                "constants": {
                    "VELVET_BASE_FAIR": 5248.0,
                    "VELVET_EDGE": 6.0,
                    "VELVET_INVENTORY_SKEW": skew,
                },
            }
        )
    for take in (10, 20, 30, 40, 60):
        rows.append(
            {
                "name": f"fair5248_edge6_take{take}",
                "constants": {
                    "VELVET_BASE_FAIR": 5248.0,
                    "VELVET_EDGE": 6.0,
                    "VELVET_MAX_TAKE_PER_ITER": take,
                },
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()

    source = BASE_STRATEGY.read_text()
    results = []
    with tempfile.TemporaryDirectory(prefix="velvet_tune_") as tmp:
        tmp_path = Path(tmp)
        for variant in variants():
            strategy = tmp_path / f"{safe_filename(variant['name'])}.py"
            strategy.write_text(apply_variant(source, variant))
            probe_pnl, _ = run_backtest(strategy, probe=True)
            full_pnl = None
            if args.full:
                full_pnl, _ = run_backtest(strategy, probe=False)
            results.append({"name": variant["name"], "probe": probe_pnl, "full": full_pnl})
    results.sort(key=lambda row: row["full"] if args.full else row["probe"], reverse=True)
    print("name,probe,full")
    for row in results[: args.top]:
        print(f"{row['name']},{row['probe']},{row['full']}")


if __name__ == "__main__":
    main()

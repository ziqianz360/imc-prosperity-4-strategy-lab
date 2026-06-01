import re
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BASE = ROOT / "round4_candidate_vouchers.py"


def run(path: Path, probe: bool) -> int:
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
        return -10**18
    matches = re.findall(r"Total profit:\s*([-0-9,]+)", done.stdout)
    if not matches:
        return -10**18
    return int(matches[-1].replace(",", ""))


def main():
    source = BASE.read_text()
    rows = []
    with tempfile.TemporaryDirectory(prefix="voucher_regime_") as tmp:
        tmp_path = Path(tmp)
        for max_vol in (0.241, 0.242, 0.243, 0.244, 0.245, 0.246, 0.247, 0.248, 0.249, 0.250):
            updated = re.sub(r"^MAX_REFERENCE_VOL = .*$", f"MAX_REFERENCE_VOL = {max_vol}", source, flags=re.MULTILINE)
            path = tmp_path / f"maxvol_{str(max_vol).replace('.', '_')}.py"
            path.write_text("import sys\nsys.path.append(%r)\n" % str(ROOT) + updated)
            rows.append((max_vol, run(path, True), run(path, False)))
    print("max_ref_vol,probe,full")
    for row in rows:
        print(f"{row[0]},{row[1]},{row[2]}")


if __name__ == "__main__":
    main()

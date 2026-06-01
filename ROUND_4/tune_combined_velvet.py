import re
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BASE = ROOT / "round4_hydrogel.py"


def replace_constant(source: str, name: str, value) -> str:
    updated, count = re.subn(rf"^{name} = .*$", f"{name} = {repr(value)}", source, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Could not replace {name}")
    return updated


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
    with tempfile.TemporaryDirectory(prefix="combined_velvet_") as tmp:
        tmp_path = Path(tmp)
        for fair in (5250.0, 5251.0, 5252.0, 5253.0, 5254.0):
            for edge in (14.0, 15.0, 16.0, 17.0):
                updated = replace_constant(source, "VELVET_BASE_FAIR", fair)
                updated = replace_constant(updated, "VELVET_EDGE", edge)
                path = tmp_path / f"fair_{fair:.0f}_edge_{edge:.0f}.py"
                path.write_text(updated)
                rows.append((fair, edge, run(path, True), run(path, False)))
    rows.sort(key=lambda row: row[3], reverse=True)
    print("fair,edge,probe,full")
    for row in rows[:20]:
        print(f"{row[0]},{row[1]},{row[2]},{row[3]}")


if __name__ == "__main__":
    main()

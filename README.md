# IMC Prosperity 4 Strategy Lab

Research notes, backtesting utilities, and round-by-round Python trading strategies for the IMC Prosperity 4 algorithmic trading competition.

## Repository Description

Round-by-round strategy development workspace for IMC Prosperity 4, including tutorial backtesting tools, market data analysis scripts, tuned trading candidates, and final submission-style traders.

## What Is Inside

This repository is organized as a competition research lab rather than a single production package. Each folder captures a different stage of strategy development:

| Path | Purpose |
| --- | --- |
| `TUTORIAL_ROUND_1/` | Tutorial-round backtester, sample strategies, optimizer experiments, and introductory strategy files. |
| `ROUND1/` | Round 1 strategy files, notebooks, market data, and local backtest outputs. |
| `Wiki_ROUND_2_data/` | Round 2 public market data. |
| `ROUND_3/` | Round 3 strategy work, experiments, datasets, notebooks, and run outputs. |
| `ROUND_4/` | Round 4 strategy candidates, tuning scripts, diagnostics, and tests. |
| `ROUND_5/` | Round 5 research scripts, sweep tools, platform log utilities, and final-style trader. |

## Suggested GitHub Name

Recommended repository name:

```text
imc-prosperity-4-strategy-lab
```

Alternative names:

```text
prosperity-4-trading-lab
imc-prosperity-research
prosperity-strategy-workbench
```

## Setup

Use Python 3.10 or newer. The scripts mostly rely on the standard library, with data analysis scripts using `pandas` and `numpy`. Some later-round tuning scripts also use the external `prosperity4bt` backtesting package.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pandas numpy
```

If you want to run the later-round backtesting/tuning scripts that import `prosperity4bt`, install that package in the same environment before running those scripts.

## Quick Start

Run the tutorial backtester:

```bash
cd TUTORIAL_ROUND_1
python run_backtest.py
```

Compare tutorial strategies:

```bash
cd TUTORIAL_ROUND_1
python run_backtest.py --compare
```

Run the Round 4 unit tests:

```bash
cd ROUND_4
python -m unittest test_round4_hydrogel.py
```

Run Round 5 research summaries:

```bash
cd ROUND_5
python research_round5.py
```

## Key Files

| File | Description |
| --- | --- |
| `TUTORIAL_ROUND_1/backtester.py` | Tutorial-round backtesting engine. |
| `TUTORIAL_ROUND_1/run_backtest.py` | Command-line entry point for tutorial strategy tests. |
| `TUTORIAL_ROUND_1/datamodel.py` | IMC-style data model classes used by tutorial strategies. |
| `ROUND1/trader_r1.py` | Round 1 strategy implementation. |
| `ROUND_3/trader_r3_zz.py` | Round 3 strategy implementation. |
| `ROUND_4/round4_hydrogel.py` | Round 4 hydrogel strategy module. |
| `ROUND_4/test_round4_hydrogel.py` | Unit tests for Round 4 hydrogel behavior. |
| `ROUND_5/research_round5.py` | Round 5 market data research and signal scanning. |
| `ROUND_5/strategy_tuner.py` | Round 5 configurable strategy tuning utility. |
| `ROUND_5/trader.py` | Round 5 final-style trader implementation. |

## What To Include In GitHub

Recommended files to include:

- Python strategy, research, tuning, and test files.
- Markdown documentation such as this README and round notes.
- Public competition CSV data if you want the project to be reproducible.
- Small notebooks that contain useful analysis, after clearing unnecessary outputs.

Recommended files to exclude:

- `__pycache__/`, `.ipynb_checkpoints/`, and other local caches.
- `.zip` submission bundles.
- `.log` files and generated platform logs.
- Timestamped run folders and generated backtest output.
- Generated research output tables that can be recreated from scripts.
- Local virtual environments and editor metadata.

## Notes

This is a personal research workspace for IMC Prosperity 4. It is not affiliated with or endorsed by IMC. The strategies here are intended for learning, experimentation, and documenting the development process.

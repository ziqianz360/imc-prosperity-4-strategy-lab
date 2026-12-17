# IMC Prosperity 4 strategy lab

I built Python trading strategies for the IMC Prosperity 4 competition and tested them against historical order books. The project follows the work from a [tutorial backtester](TUTORIAL_ROUND_1/backtester.py) through [options experiments](ROUND_3/experiments.md) to a [Round 5 trader](ROUND_5/trader.py).

## One decision from Round 3

When should the trader stop opening short calls as the underlying rises? I varied the cutoff while keeping the rest of the strategy fixed.

| Short-call cutoff | Simulated P&L across three days |
| --- | ---: |
| 5,258 | 309,385.0 |
| 5,262 (baseline) | 321,139.5 |
| 5,265 | 333,940.0 |

The higher cutoff improved simulated P&L on all three historical days. These values are in competition units and apply to this local backtest only. The [experiment log](ROUND_3/experiments.md) records the product breakdown and trade-offs, including the effect of limiting exposure to the underlying.

## Repository guide

| Path | Purpose |
| --- | --- |
| `TUTORIAL_ROUND_1/` | Tutorial-round backtester, sample strategies, optimizer experiments, and introductory strategy files. |
| `ROUND1/` | Round 1 strategy files, notebooks, market data, and local backtest outputs. |
| `Wiki_ROUND_2_data/` | Round 2 public market data. |
| `ROUND_3/` | Round 3 strategy work, experiments, datasets, notebooks, and run outputs. |
| `ROUND_4/` | Round 4 strategy candidates, tuning scripts, diagnostics, and tests. |
| `ROUND_5/` | Round 5 research scripts, sweep tools, platform log utilities, and final-style trader. |

## Setup

Use Python 3.10 or newer. The scripts mostly rely on the standard library, with data analysis scripts using `pandas` and `numpy`. Some later-round tuning scripts also use the external `prosperity4bt` backtesting package.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pandas numpy
```

If you want to run the later-round backtesting/tuning scripts that import `prosperity4bt`, install that package in the same environment before running those scripts.

## Quick start

Run each example from the repository root.

Run the tutorial backtester:

```bash
(cd TUTORIAL_ROUND_1 && python run_backtest.py)
```

Compare tutorial strategies:

```bash
(cd TUTORIAL_ROUND_1 && python run_backtest.py --compare)
```

Run the Round 4 unit tests:

```bash
(cd ROUND_4 && python -m unittest test_round4_hydrogel.py)
```

Run Round 5 research summaries:

```bash
(cd ROUND_5 && python research_round5.py)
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

## Notes

This is a personal research workspace for IMC Prosperity 4. It is not affiliated with or endorsed by IMC. The strategies here are intended for learning, experimentation, and documenting the development process.

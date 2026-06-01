# Round 3 Experiments

## Workflow Guardrails

- Objective: improve robust product-level performance across all three historical days.
- Do not use absolute timestamp exits or any hard-coded flattening by time.
- Prefer simple, interpretable, price-based, spread-aware, and inventory-aware logic.
- Test one change at a time and reject changes that increase churn or create unstable product losses.

## Current Strategy Snapshot

- `HYDROGEL_PACK`: fair `10000`, `beta=0.05`, `take_threshold=12`, `passive_threshold=18`, `passive_size=8`
- `VELVETFRUIT_EXTRACT`: fair `5250`, `beta=0.05`, `take_threshold=15`, `passive_threshold=20`, `passive_size=8`
- Options use anchored Black-Scholes fair value with `S_fair=5250`, `TTE=5/365`, `r=0`
- Active option products: `VEV_5000`, `VEV_5100`, `VEV_5200`, `VEV_5300`, `VEV_5400`
- Short-call underlying filter: do not open new short calls when `VELVETFRUIT_EXTRACT mid > 5265`
- Short-call delta cap: do not open new short calls when combined underlying-plus-options delta is already below `-520`

## Baseline

Source: fresh confirmed rerun `backtest-1777152307991`, which matches the earlier saved run and the quoted local baseline totals.

| Experiment | Change | Total PnL | Hydrogel | Velvetfruit | Options total | Worst active product | Keep? |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| Baseline | Current code | 321139.5 | 136991.0 | 96603.5 | 87545.0 | `VEV_5400` `+685.0` | Yes |
| Filter-5258 | Tighten short-call filter from `5262` to `5258` | 309385.0 | 136991.0 | 96603.5 | 75790.5 | `VEV_5400` `+707.0` | No |
| Filter-5265 | Loosen short-call filter from `5262` to `5265` | 333940.0 | 136991.0 | 96603.5 | 100345.5 | `VEV_5400` `+663.0` | Yes |
| Filter-5265 + VEV5500 | Add tiny `VEV_5500` sleeve (`cap=25`, `entry=4`, `exit=3`, `beta=0.05`) | 333968.0 | 136991.0 | 96603.5 | 100373.5 | `VEV_5500` `+28.0` | No |
| Filter-5265 + HGP take 11 | Lower `HYDROGEL_PACK take_threshold` from `12` to `11` | 332341.0 | 135392.0 | 96603.5 | 100345.5 | `VEV_5400` `+663.0` | No |
| Filter-5265 + VFE take 14 | Lower `VELVETFRUIT_EXTRACT take_threshold` from `15` to `14` | 334867.5 | 136991.0 | 97531.0 | 100345.5 | `VEV_5400` `+663.0` | No |
| Filter-5265 + VFE take 16 | Raise `VELVETFRUIT_EXTRACT take_threshold` from `15` to `16` | 333157.0 | 136991.0 | 95820.5 | 100345.5 | `VEV_5400` `+663.0` | No |
| Filter-5265 + delta cap -260 | Add net short-delta cap for new short calls at `-260` | 323092.5 | 136991.0 | 96603.5 | 89498.0 | `VEV_5400` `+765.0` | No |
| Filter-5265 + delta cap -350 | Add net short-delta cap for new short calls at `-350` | 328748.5 | 136991.0 | 96603.5 | 95154.0 | `VEV_5400` `+765.0` | No |
| Filter-5265 + delta cap -450 | Add net short-delta cap for new short calls at `-450` | 330912.0 | 136991.0 | 96603.5 | 97317.5 | `VEV_5400` `+765.0` | No |
| Filter-5265 + delta cap -500 | Add net short-delta cap for new short calls at `-500` | 331113.0 | 136991.0 | 96603.5 | 97518.5 | `VEV_5400` `+663.0` | No |
| Filter-5265 + delta cap -520 | Add net short-delta cap for new short calls at `-520` | 331586.0 | 136991.0 | 96603.5 | 97991.5 | `VEV_5400` `+663.0` | Yes |
| Filter-5265 + delta cap -540 | Add net short-delta cap for new short calls at `-540` | 332467.0 | 136991.0 | 96603.5 | 98872.5 | `VEV_5400` `+663.0` | No |
| Filter-5265 + VFE delta hedge | Treat option delta as full extra inventory in `VELVETFRUIT_EXTRACT` | 250611.5 | 136991.0 | 13275.0 | 100345.5 | `VEV_5400` `+663.0` | No |
| Delta cap -520 + VEV5300 cap 100 | Reduce `VEV_5300` max abs position from `150` to `100` | 331165.0 | 136991.0 | 96603.5 | 97570.5 | `VEV_5400` `+663.0` | No |
| Delta cap -520 + VEV5400 cap 25 | Reduce `VEV_5400` max abs position from `50` to `25` | 331174.5 | 136991.0 | 96603.5 | 97579.0 | `VEV_5400` `+251.5` | No |
| Delta cap -520 + VEV5300 exit 2 | Lower `VEV_5300` reverse exit threshold from `3` to `2` | 331269.0 | 136991.0 | 96603.5 | 97673.5 | `VEV_5400` `+663.0` | No |
| Dynamic option fair, short-vol rewrite | Use live underlying-based option fair, remove default long-call entries | 230376.5 | 136991.0 | 96603.5 | -3218.0 | `VEV_5300` `-1390.0` | No |
| Dynamic option fair + drop VEV5000 | Trade only `VEV_5100` to `VEV_5400` around dynamic fair | 227995.0 | 136991.0 | 96603.5 | -5599.5 | `VEV_5100` `-2856.5` | No |
| Hydrogel nonlinear inventory control | Stronger Hydrogel-only inventory skew and reduced same-direction passive quoting when loaded | 325603.0 | 131008.0 | 96603.5 | 97991.5 | `VEV_5400` `+663.0` | Yes |
| Hydrogel release rule | Add explicit Hydrogel inventory release near fair when heavily loaded | 316137.0 | 121542.0 | 96603.5 | 97991.5 | `VEV_5400` `+663.0` | No |
| Delta cap -520 + VEV5100 cap 100 | Reduce `VEV_5100` max abs position from `160` to `100` | 318295.0 | 136991.0 | 96603.5 | 79700.5 | `VEV_5400` `+663.0` | No |
| Delta cap -520 + VEV5100 cap 130 | Reduce `VEV_5100` max abs position from `160` to `130` | 325398.0 | 136991.0 | 96603.5 | 86803.5 | `VEV_5400` `+663.0` | No |

## Current Recommendation

- Strategy file keeps two accepted live-aware changes versus baseline:
  - `MAX_UNDERLYING_FOR_SHORT_CALLS = 5265`
  - `MAX_NET_SHORT_DELTA_FOR_NEW_SHORT_CALLS = -520`
- Confirmed rerun: `backtest-1777153733227`
- Total PnL: `331586.0`
- Improvement versus baseline: `+10446.5`
- Own trades: `2373` versus baseline `2231`

## Backtest Best

- Highest pure historical backtest seen so far remains `Filter-5265` at `333940.0`.
- After inspecting the real test archive, this is no longer the sole objective because the live run showed severe short-delta concentration and a large path drawdown.

## Live Archive Notes

- Archive inspected: `/Users/zhuziqian/Downloads/434326.zip`
- Submitted code in `434326.py` matched the local strategy variant with only the `5265` underlying short-call filter.
- Real test result from `434326.json`: final profit `+3653.24`
- Overall path statistics from `graphLog`:
  - Peak PnL: about `+15943.95`
  - Worst point: about `-7387.22`
  - Peak-to-trough drawdown after the peak: about `23285`
- Final live positions were heavily concentrated in short calls and short underlying:
  - `VELVETFRUIT_EXTRACT -176`
  - `VEV_5100 -160`, `VEV_5300 -150`, `VEV_5200 -60`, `VEV_5400 -50`, `VEV_5000 -82`
- Live trade history showed repeated option sells with very few buybacks:
  - `VEV_5300`: sold `150`, bought `0`
  - `VEV_5200`: sold `60`, bought `0`
  - `VEV_5400`: sold `50`, bought `0`
  - `VELVETFRUIT_EXTRACT`: sold `200`, bought `24`
- Reconstructed live net delta reached roughly `-573`, which is the main failure mode this round targeted.

## Current Live Run Notes

- Archive inspected: `/Users/zhuziqian/Downloads/435135.zip`
- Submitted code in `435135.py` matched the current local recommended strategy exactly.
- Real test result from `435135.json`: final profit `+3020.24`
- The overall path was still poor:
  - Peak PnL: about `+15310.95`
  - Worst point: about `-7974.49`
  - Peak-to-trough drawdown after the peak: about `23285`
- Final live positions were still effectively the same concentrated short book as before:
  - `VELVETFRUIT_EXTRACT -176`
  - `VEV_5100 -160`, `VEV_5300 -150`, `VEV_5200 -60`, `VEV_5400 -50`, `VEV_5000 -82`
- Compared with the previous live archive, the main execution change was in `VEV_5000`:
  - Previous run: bought `52`, sold `134`
  - Current run: bought `15`, sold `97`
- The delta cap did change live behavior, but it mostly affected `VEV_5000`; the problematic `VEV_5100/5200/5300/5400` short stack remained largely unchanged.

## Hydrogel Rewrite Live Notes

- Archive inspected: `/Users/zhuziqian/Downloads/436105.zip`
- Submitted code in `436105.py` matched the Hydrogel nonlinear inventory-control rewrite exactly.
- Real test result from `436105.json`: final profit `+1545.24`
- Compared with the previous live run `435135`:
  - Total result worsened from about `+3020` to about `+1545`
  - Hydrogel final PnL fell from about `+1674.62` to about `+199.62`
  - Hydrogel worst point worsened from about `-7285.25` to about `-8760.25`
  - Hydrogel trade count shrank materially: buys `400 -> 337`, sells `200 -> 137`
- Other products were effectively unchanged, which makes the conclusion clear:
  - the Hydrogel rewrite was the source of the live deterioration
  - it should not remain in the main strategy

## Filter Sweep Notes

- `5258` was too restrictive. It cut own trades from `2231` to `2064` and reduced option PnL on days 0 and 1 far more than it helped day 2.
- `5265` improved all three days simultaneously:
  - Day 0: `118816.0 -> 122973.0`
  - Day 1: `123256.0 -> 129642.5`
  - Day 2: `79067.5 -> 81324.5`
- The gain came mostly from `VEV_5000` and `VEV_5100`, while every active product stayed positive.

## Delta Cap Notes

- The live archive showed that the core risk was not entry quality on delta-one products but uncontrolled accumulation of short call delta.
- Tight caps such as `-260` and `-350` hurt the backtester too much.
- Very loose caps such as `-540` barely engaged on the live path.
- `-520` was the best compromise in this family:
  - It still blocked part of the late live short-call stacking regime.
  - It preserved strong historical performance across all three days.
  - It reduced day-2 backtest PnL only modestly versus the pure backtest-best `5265` variant.
- The subsequent live archive showed this cap was not enough by itself to materially change the final concentration in `VEV_5100`, `VEV_5200`, `VEV_5300`, and `VEV_5400`.

## Structural Analysis Notes

- Hydrogel showed the clearest stable mean-reversion signal in the raw data.
  - Across all three days, 20-tick forward reversal after `20`-point deviations was about `+1.0` to `+1.4`.
- Velvetfruit also mean-reverted, but more weakly and less consistently on day 2.
- Option analysis against a dynamic underlying-based Black-Scholes fair showed:
  - `VEV_5100` to `VEV_5400` were structurally rich on most timestamps.
  - Positive buy edge for opening long calls was essentially absent across all active strikes.
  - `VEV_5000` was much less consistently rich than the higher strikes once fair was tied to the current underlying.

## Hydrogel Rewrite Notes

- The live archives showed Hydrogel repeatedly getting stuck with large inventory and giving back a substantial amount before finishing.
- A full-book nonlinear inventory rewrite hurt the historical backtest too much.
- The kept structural change narrows that idea to Hydrogel only:
  - inventory beta increases with Hydrogel position size
  - passive Hydrogel quotes shrink and eventually stop in the same direction once inventory is already large
- This is a meaningful behavioral rewrite rather than a one-tick threshold change, and it preserves a still-strong historical result while specifically targeting the live inventory failure mode.
- After the live `436105` archive arrived, this hypothesis was falsified in practice.
- The Hydrogel nonlinear rewrite materially worsened live Hydrogel performance, so it has been removed from the recommended strategy.

## Delta-One Threshold Notes

- `HYDROGEL_PACK take_threshold=11` added churn without improving robustness.
  - Total: `333940.0 -> 332341.0`
  - Hydrogel: `136991.0 -> 135392.0`
- `VELVETFRUIT_EXTRACT take_threshold=14` gave the best raw backtest total, but the improvement came from leaning harder into days 0 and 1 while weakening the softest day 2:
  - Day 0: `122973.0 -> 124235.0`
  - Day 1: `129642.5 -> 130349.0`
  - Day 2: `81324.5 -> 80283.5`
- `VELVETFRUIT_EXTRACT take_threshold=16` did the opposite: it helped day 2 but gave back more on days 0 and 1 than it recovered overall.
- Because the user objective is stable multi-day performance, the accepted strategy keeps `VELVETFRUIT_EXTRACT take_threshold=15`.

## Rejected Idea Notes

- `VEV_5500` with a tiny conservative sleeve was mildly profitable in backtest (`+28.0` total) but too small to justify extra live complexity and model-risk surface.
- For a stability-focused version, that trade is better left out unless future evidence shows a more durable edge.
- Using option delta as full extra inventory pressure inside `VELVETFRUIT_EXTRACT` was far too aggressive and collapsed underlying PnL in backtest.
- Additional live-informed tweaks on `VEV_5300`/`VEV_5400` did not beat the clean `-520` delta-cap base in backtest, so they were not kept.
- The dynamic-fair short-vol option rewrites were conceptually interesting but did not survive contact with the historical data, so they were not kept.
- Cutting `VEV_5100` risk budget is still a plausible live-risk branch, but even a moderate cut to `130` reduced historical total from `331586.0` to `325398.0`, so it was not promoted to the mainline strategy without stronger live evidence.

## Baseline By Day

| Day | Total PnL | Hydrogel | Velvetfruit | Options total | Own trades |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 118816.0 | 51599.0 | 32804.0 | 34413.0 | 803 |
| 1 | 123256.0 | 43989.0 | 44951.5 | 34315.5 | 799 |
| 2 | 79067.5 | 41403.0 | 18848.0 | 18816.5 | 629 |
| Total | 321139.5 | 136991.0 | 96603.5 | 87545.0 | 2231 |

## Baseline By Product

| Product | Day 0 | Day 1 | Day 2 | Total |
| --- | ---: | ---: | ---: | ---: |
| `HYDROGEL_PACK` | 51599.0 | 43989.0 | 41403.0 | 136991.0 |
| `VELVETFRUIT_EXTRACT` | 32804.0 | 44951.5 | 18848.0 | 96603.5 |
| `VEV_5000` | 16391.0 | 14388.0 | 5712.0 | 36491.0 |
| `VEV_5100` | 16096.0 | 17227.5 | 7119.5 | 40443.0 |
| `VEV_5200` | 1015.0 | 1911.0 | 2212.0 | 5138.0 |
| `VEV_5300` | 611.0 | 734.0 | 3443.0 | 4788.0 |
| `VEV_5400` | 300.0 | 55.0 | 330.0 | 685.0 |
| `VEV_5500` | 0.0 | 0.0 | 0.0 | 0.0 |
| `VEV_4000` | 0.0 | 0.0 | 0.0 | 0.0 |
| `VEV_4500` | 0.0 | 0.0 | 0.0 | 0.0 |
| `VEV_6000` | 0.0 | 0.0 | 0.0 | 0.0 |
| `VEV_6500` | 0.0 | 0.0 | 0.0 | 0.0 |

## Reproducibility Note

Fresh reruns work when the backtester is launched from the `mac_tf` conda environment with `DYLD_LIBRARY_PATH` exported from that env:

```bash
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate mac_tf
export DYLD_LIBRARY_PATH="$CONDA_PREFIX/lib:$DYLD_LIBRARY_PATH"
rust_backtester --trader trader_r3_zz.py --dataset round3
```

Use this launch pattern for every future experiment in this workspace.

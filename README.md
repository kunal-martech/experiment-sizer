# experiment-sizer

Plan an A/B test before you launch it. Find out how many visitors and days you need, the smallest lift you can detect, and how much early "peeking" inflates false wins. Every formula is checked by simulation.

## Why it matters

Many marketing tests are called after three days, or are too small to see the change they hope for. This tool tells you up front whether a test is worth running. It is a pre-test planner. It does not analyse results after the fact.

## Quick start

Python 3.9 or newer. No installs, standard library only.

```
python3 -m experiment_sizer size --baseline 0.10 --mde-rel 0.20 --daily-traffic 1000
python3 -m experiment_sizer size --plans samples/plans.csv
python3 -m experiment_sizer mde --baseline 0.05 --daily-traffic 1000 --max-days 14
python3 -m experiment_sizer peeking --baseline 0.10 --daily-traffic 2000 --days 14 --sims 500
python3 -m experiment_sizer check-power --baseline 0.10 --mde-rel 0.20 --sims 300
python3 -m experiment_sizer size --type mean --baseline 4.20 --sd 18 --mde-rel 0.10 --daily-traffic 2500
```

Add `--json` for machine-readable output. `samples/plans.csv` is SYNTHETIC (fictional brands, invented numbers).

## How to read the results

- **MDE (minimum detectable effect):** the smallest lift the test can reliably see. Smaller real changes will probably be missed.
- **Power:** the chance the test catches a real lift of MDE size. 80% is the usual goal.
- **Alpha:** the false-alarm rate. 0.05 means 1 in 20 no-effect tests still shows a "win".
- **Peeking:** checking results every day and stopping at the first "win". Each look is another chance for a false win.
- **Variants:** with more than one change against control, alpha is Bonferroni-adjusted (divided by the number of changes). The output says so.
- **Whole weeks:** days are rounded up to whole weeks by default, because weekday and weekend visitors differ. Turn off with `--no-week-rounding`.
- **Warnings:** the tool tells you in plain English if a test needs more than 8 weeks, if the MDE is above 50% relative, or if the baseline is under 0.5%.

## Results

All numbers below come from `python3 scripts/measure.py` (full output in `docs/measure-output.txt`). The visitors are simulated, so every figure is from SYNTHETIC data.

- Computed sample sizes hit 79.3% to 82.0% measured power against the 80% target across 4 scenarios (2,000 simulated tests each, synthetic data).
- Daily peeking for 14 days raised false wins from 5.0% to 23.2% in 2,000 simulated no-effect tests (10% baseline, 2,000 visitors a day, synthetic data). For 28 days it went from 5.1% to 26.0%.
- A Bonferroni correction across the daily looks brought false wins back to 2.5% (14 days) and 0.9% (28 days), at or below the 5% target. It is conservative. A single look at the end is the simplest fix.
- The measurement run took about 0.1 to 0.2 seconds on a laptop.

## Limits

- Conversion rates use a normal approximation. Very small samples are less accurate. Online calculators can differ by a few percent.
- Means assume a known standard deviation and roughly normal averages.
- Peeking simulations assume independent visitors and one look per day.
- Simulations draw counts from a normal approximation when both expected counts are at least 30 (exact coin flips otherwise).
- Input limits: a total sample over 1,000,000,000 is rejected as not realistic; plans longer than 3,650 days get a warning and `--max-days` above 3,650 is rejected; alpha must be at least 1e-12.
- Simulation caps: `--sims` is capped at 5,000; `check-power` is capped at 5,000,000 visitors in total (and rare-event runs that would take too long are refused); `peeking --days` is capped at 365.
- Peeking splits daily traffic evenly between two arms and rounds down for odd numbers (for example 41 a day becomes 20 per arm); it warns when per-arm traffic is under 30 a day.
- Plans CSV: UTF-8 (BOM allowed); each row needs the same number of cells as the header; errors name the row, for example "row 3: mean plans need an sd column".
- It plans tests. It does not analyse finished ones, and it does not cover sequential-testing methods beyond Bonferroni.

## Tests

114 automated tests. Run with either interpreter:

```
python3 -m unittest discover -s tests
/usr/bin/python3 -m unittest discover -s tests
```

## Files

- `experiment_sizer/core.py` - sample size, MDE, warnings, input checks
- `experiment_sizer/sim.py` - seeded simulations for power and peeking
- `experiment_sizer/report.py` - Markdown tables and plans CSV loader
- `experiment_sizer/cli.py` - command line (`size`, `mde`, `peeking`, `check-power`)
- `samples/plans.csv` - 8 SYNTHETIC test plans
- `scripts/measure.py` - the big simulation run behind the Results numbers
- `docs/measure-output.txt` - saved output of that run
- `docs/decisions.md` - design trade-offs
- `docs/product-notes.md` - problem, users, metrics, scope
- `tests/` - unit and command line tests

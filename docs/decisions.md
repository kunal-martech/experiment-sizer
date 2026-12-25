# Decisions

## 1. Which sample-size formula
- **Context:** Calculators disagree by a few percent.
- **Options considered:** Pooled-only variance; unpooled-only; pooled under H0 and unpooled under H1; exact tests.
- **Chosen:** Two-proportion normal approximation, pooled under H0, unpooled under H1.
- **Why:** It is the textbook form and matches the pooled z-test used in the simulations.
- **Trade-off accepted:** Slightly off for tiny samples or extreme rates. Other calculators can differ by a few percent.
- **How we'd measure it (proposed):** Compare achieved power to target across a grid of baselines.
- **Evidence:** `core.n_control_rate`; `tests/test_core.py::TestRateFormula` (hand-computed 3,841, 8,158, 1,565, 1,094); `scripts/measure.py` (79.3%-82.0% power).

## 2. Normal approximation for simulated counts
- **Context:** Thousands of simulated tests with thousands of visitors each must run in seconds on an 8 GB laptop.
- **Options considered:** Exact Bernoulli loops everywhere; normal approximation everywhere; hybrid.
- **Chosen:** Normal draw (rounded, clipped to 0..n) when n*p and n*(1-p) are both at least 30; exact loop otherwise.
- **Why:** The approximation is accurate in that range and cuts runtime by orders of magnitude.
- **Trade-off accepted:** Tail behaviour is slightly approximate.
- **How we'd measure it (proposed):** Compare against an exact binomial on a few cases.
- **Evidence:** `sim.binom`; `tests/test_sim.py::TestBinom`.

## 3. Bonferroni for several variants
- **Context:** Testing 2 or more changes against control raises the chance of at least one false win.
- **Options considered:** No correction; Bonferroni; Holm or Dunnett.
- **Chosen:** Bonferroni, dividing alpha by the number of treatment-vs-control comparisons, and say so in the output.
- **Why:** Simple to explain and slightly conservative.
- **Trade-off accepted:** Needs more traffic than Dunnett would.
- **How we'd measure it (proposed):** Simulate family-wise false-win rate with 3 arms.
- **Evidence:** `core.adjusted_alpha`; `tests/test_core.py::TestVariantsAndSplit`.

## 4. Round days up to whole weeks by default
- **Context:** Weekday and weekend behaviour differ, so a test ending mid-week is biased.
- **Options considered:** Exact days; always whole weeks; option with a default.
- **Chosen:** Whole weeks by default, `--no-week-rounding` to switch off, with a warning that shows the original number.
- **Why:** It is the safer default for marketers. The raw figure stays visible.
- **Trade-off accepted:** Up to 6 extra days on short tests.
- **How we'd measure it (proposed):** Share of users who switch the option off.
- **Evidence:** `core._finish`; `tests/test_core.py::TestDays`.

## 5. Show the cost of peeking, offer two fixes
- **Context:** Daily peeking is the most common mistake. Marketers need to see the number.
- **Options considered:** Just warn in text; simulate; implement group-sequential boundaries.
- **Chosen:** Simulate A/A tests with a daily naive z-test, and compare one fixed look and Bonferroni across looks.
- **Why:** Honest and measurable, with no heavy theory.
- **Trade-off accepted:** Bonferroni across looks is conservative (2.5% at 14 days, 0.9% at 28 days, against a 5% target). Proper sequential boundaries would use traffic better.
- **How we'd measure it (proposed):** Add Pocock or O'Brien-Fleming boundaries and compare power.
- **Evidence:** `sim.peeking`; `tests/test_sim.py::TestPeeking`; `docs/measure-output.txt`.

## 6. Standard library only, seeded simulations
- **Context:** The tool should run anywhere with plain Python 3.9.
- **Options considered:** numpy and scipy; standard library.
- **Chosen:** `statistics.NormalDist` and `random.Random` with explicit seeds.
- **Why:** Zero installs and repeatable numbers.
- **Trade-off accepted:** Slower than vectorised code, so tests use at most 300 simulations and big runs live in `scripts/measure.py`.
- **How we'd measure it (proposed):** Time to first result for a new user.
- **Evidence:** `tests/` runs in about a tenth of a second; `scripts/measure.py` output runtime.

## 7. Plain-English errors and warnings
- **Context:** Users are marketers, not statisticians.
- **Options considered:** Raise raw exceptions; custom error type with messages.
- **Chosen:** `InputError` with a one-line fix, printed as `Error: ...` with exit code 2.
- **Why:** People can correct input without reading a traceback.
- **Trade-off accepted:** Some messages are longer than strictly necessary.
- **How we'd measure it (proposed):** Count of repeated invalid runs in usability tests.
- **Evidence:** `core.InputError`; `tests/test_core.py::TestValidation`; `tests/test_cli.py::test_error_is_plain`.

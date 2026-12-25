# Product notes

## Problem
Marketers and APMs launch A/B tests without knowing the traffic needed, then call them after a few days. Underpowered tests miss real wins. Peeked tests produce false ones.

## Target users
Marketers and APMs planning email, landing page and ad tests with limited traffic.

## Jobs to be done
- "Tell me if this test is feasible with my traffic."
- "Tell me the smallest change I can realistically detect."
- "Show me why I should not stop the test early."

## Success metrics (proposed, assumptions)
- Share of planned tests with a documented sample size before launch.
- Share of tests that run to their planned length.
- Fewer tests ended as "inconclusive" because of low power.

## What was cut and why
- Web calculator page: optional in the spec, left out to keep the tested Python core small.
- Sequential-testing boundaries (Pocock, O'Brien-Fleming): more theory than a first version needs.
- Bayesian methods: a different decision framework.
- Post-test analysis: covered by a separate tool.

## What's next
- Static web page with the same `size` numbers and a parity test.
- Proper sequential boundaries.
- Variance reduction (for example using pre-test data) for means.

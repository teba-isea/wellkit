---
name: wellkit-lab
description: Compare Wellkit builds on synthetic reservoir-engineering controls, investigate a failed check, or export a selected comparison. Use for Wellkit scientific experiments and reproducibility reviews.
---

# Wellkit Lab

Start at `specs/catalog.toml`. Resolve the engineering question to a workflow, its active contracts and example. Follow `superseded` before selecting any fixture. Look up the published equation, units and domain. Record an inaccessible source as an evidence gap. For another implementation, record its commit, license, assumptions and shared ancestry.

Use [the run guide](../../../research/README.md) from an approved checkout. Keep the candidate in a separate checkout. Run both installations with the approved checkout's tools and the same Python version. Store studies outside Git. Use one question, a fixed selection rule and a finite attempt/time budget. When the request has no budget, run a single baseline/candidate pair. Stop on exhaustion, an incompatible protocol or a case outside the stated domain.

Use the [decision record](../../../research/study-record.md) to distinguish verifying a calculation, offering an explicit option, and adopting a policy. For a data study, check a small end-to-end slice of identity, units, issuance versions and target availability before bulk collection. Record prior exposure by identity, group and period. Use a previous result if it already resolves the decision.

1. Measure baseline before proposing edits. Record the hypothesis, units, independent expectation, success criterion and maximum tolerated regression locally.
2. Change only the candidate. Record each attempt under a fresh run label. An exit of 1 is evidence of a failed control. An exit of 2 requires a valid rerun.
3. Compare on identical definitions. Check public API behavior at boundaries and downstream workflows. A green screen alone cannot rank two passing builds. A change in acceptance criteria belongs in a separate reviewed protocol revision, followed by a new baseline.
4. Export only a requested pair. Verify the selected result from a clean installation. Inspect the exported evidence and record the selection process separately. Keep proprietary inputs, investigator notes, local paths and third-party downloads private.
5. Report the largest relevant discrepancy, physical interpretation, limitations and exact reproduction command. Close with an action, observed cost and the evidence needed to reopen the question. When a review finds a numerical gap, preserve the original outcome and add the independent regression to a separate protocol revision. Escalate scientific or numerical changes for independent review before integration. Never publish studies or tag releases as part of a local comparison.

For a new [production forecast study](../../../research/production-forecasting.md), specify the decision, target, measurement basis and information available at issuance. Separate realized oil, operating scenarios and potential under test conditions. Identify a measured failure and a rival that could falsify the proposed improvement. Freeze the information split across all wells, fallback, practical gain, risk limits and stop rule outside the candidate. Reserve untouched confirmation data for a frozen finalist.

For DCA hindcasts, follow the [retrospective protocol](../../../research/dca-protocol.md). Run the synthetic control first. Keep raw reports local and report failed forecasts alongside paired errors.

For history-length questions run the [window study](../../../research/dca-windows.md) with `--windows`. Keep the forecast origin and target months fixed across policies.

For interruptions and recency, run [DCA-003](../../../research/dca-operations.md) with `--operations`. Check expected abstentions, report coverage and distinguish observed volume changes from verified operational events.

For recorded operating time, run [DCA-004](../../../research/dca-uptime.md) with `--uptime`. Separate missing hours from stops and compare calendar oil on matched dates without future hours.

For repeated historical validation, run [DCA-005](../../../research/dca-selection.md) with `--selection`. Report abstentions, accepted forecasts and the full fallback policy against the last rate separately. Acceptance cannot identify flow regime.

For [dated forecast comparisons](../../../research/dca-comparison.md), use one or more `--compare-at` month ends and an explicit `--lag-months`. Prefer publication dates from the source. Disclose a simulated lag on snapshots. Report unscored horizons, failures and paired error bounds separately.

For synthetic boundary effects use [DCA-007](../../../research/dca-boundary.md) with its separate SciPy check. Report the rate departure and the late exponential criterion separately, including overlap and resolution sensitivity.

For known pressure steps run [DCA-008](../../../research/dca-superposition.md). Preserve signed volumes, distinguish zero flux from zero drawdown, and report inversion coverage and sensitivity alongside crossing times.

# Wellkit Lab decision record

**English** · [Español](study-record.es.md) · [Wellkit Lab](README.md)

Copy the record below into the local study directory. Complete the question,
minimum evidence and stop condition before scoring. Use the
[catalog](../specs/catalog.toml) to find the active contract and checks.
If a prior study already answers the question, link to it and use its result
to make the decision.

## Choose the decision the test can change

| Decision | Evidence that can change it |
| --- | --- |
| Verify a calculation or offer it as an explicit method | A source or derivation, units, domain, and expected results and rejections from a clean installation. Add an independent case for each failure that changes behavior. |
| Offer a fitted model within a domain | Compare with the current method and a simple baseline. Freeze training, selection and forecasts before inspecting outcomes. Confirm the practical effect, bias and severe errors in groups and periods that represent the domain. |
| Change a default or use the method for decisions in Flucto | Check the complete workflow with users and authorized data. Measure the gain in the target population, forecast availability, error cost, abstentions and review effort. |

Better forecast availability can solve a problem while error on comparable
forecasts stays the same. For optional methods, document their domain and make
operating assumptions explicit inputs. Scope a cohort result to that cohort.
A pressure calculation, an integral comparison and a forecast evaluation answer
different engineering questions.

## Check what matters before investing

- **Inspect a small sample of the source.** Check identity and units, one pre-cutoff history, and the first and last target months. For an issuance-date test, check when each version became available. Record simulated publication lags and the comparison they support. Aggregated data may support a different question. Preserve missing observations and zeros separately.
- **Record previous exposure to the panel.** Identify overlap by well, group and period across training, diagnosis, calibration and confirmation. State which dimensions are new. Record any decision blocked by missing targets or independent periods. Follow the [forecast study guide](production-forecasting.md) for matched evaluation at issue dates.
- **Budget for the decision.** Set an attempt limit and a measurable time or compute budget. Start with a simple baseline and a comparison capable of changing the decision. Reuse readers, sources and evaluators. Delegate repeated extraction or checks when it saves duplicated effort. Record observable cost, including human review when relevant.
- **Preserve acceptance criteria.** Keep them outside the candidate. If a failure uncovers a gap in the checks, keep the original result and add a case that reproduces it. Verify the case with an independent oracle. A protocol revision reevaluates the same baseline before judging the candidate. A different target calls for a separate comparison with the earlier decision retained.

## Close with an action

Use **adopt within a domain**, **offer as an explicit option**, **retain as an
experiment**, **discard** or **blocked on missing evidence**. Record the change
that follows and the evidence that could reopen the question. If a criterion
fails or the budget runs out, keep a reproducible negative result. A follow-up
needs a new decision or evidence capable of changing the earlier one. When
shipping a correction, link the regression case and updated contract in the PR.

```markdown
# Study name

## Before scoring
- Decision, owner and smallest useful effect
- Current method, simple reference and proposed change
- Source, permission, identity, units, versions available at issuance and outcomes
- Previous overlap by identity, group and date. Confirmation data to keep closed
- Candidate, evaluator and data fingerprints. Metric, tolerable harm and missing-target policy
- Attempt limit, budget and stopping condition

## At closure
- Paired result, coverage, worst deterioration and domain
- Independent verification and reproduction command
- Observed cost and amendments to the plan
- Decision, correction, missing evidence and reopening condition
```

Keep errors, outcomes, third-party files and variants in the local lab.
Share the decision and a synthetic case under the
[export rules](README.md#interpret-and-share).

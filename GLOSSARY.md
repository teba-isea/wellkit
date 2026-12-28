# Wellkit

The words Wellkit uses for wells, their measurements and what can be concluded from them.

## Language

### Well tests

**Rejected test**:
A well test that the engineer marked as not to be used. It never supplies a value.
_Avoid_: Invalid test, bad test

**Impossible test**:
A well test whose own numbers cannot all be true, such as a negative rate or a water cut above 1. It never supplies a value.
_Avoid_: Invalid test, wrong test, inconsistent test

**Doubtful test**:
A well test whose numbers are suspicious but possible. It supplies a value, with a warning.
_Avoid_: Suspect test, flagged test

**Sound test**:
A well test that is neither a **Rejected test** nor an **Impossible test**. A **Doubtful test** is sound.
_Avoid_: Valid test, good test

**Test to check**:
A well test the engineer is asked to look at: an **Impossible test**, a **Doubtful test**, one that repeats or contradicts another record of its date, one that stops the well or shows no oil, or one that does not fit the well's past. It may still be right.
_Avoid_: Suspect test, bad test

**Reading**:
A sensor value of a well at one instant, such as its pump speed. It is not a well test.
_Avoid_: Measurement, sample

### Wells

**Stopped well**:
A well whose latest **Sound test** that says anything about production reads zero, or whose newer **Reading** gives zero speed.
_Avoid_: Shut-in well, inactive well, dead well

**Well without oil**:
A well that gives water or liquid but whose latest **Sound test** that measured oil read none. A **Stopped well** is not one.
_Avoid_: Dry well, watered-out well

### Answers

**Test range**:
The interval in which a new well test would be expected to read. It is not an interval for the true rate.
_Avoid_: Confidence interval, error bar, uncertainty

**Forecast range**:
The interval in which a future volume is expected to fall, learned from how far past forecasts missed.
_Avoid_: Confidence interval, P10-P90

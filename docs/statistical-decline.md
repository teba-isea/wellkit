# Score a curve against data

`objective(theta, observations, *, loss, weights)` is stable, in Python and
through [`wellkit.call`](python-api/serialization.md#call-with-json-values).
It returns a `Loss` with the data term, the effective weights and the analytic
gradient. Lower is better for the same observations, loss and weights.

```python
from math import log

from wellkit.statistical_decline import Observation, PowerLoss, Weights, objective

rows = [Observation(age=0, rate=110, availability=1),
        Observation(age=100, rate=20, availability=0.5)]
# q0 = 100, b = 0.5 and D = 0.02 per unit of age.
result = objective(
    (log(10000), log(100), 0), rows, loss=PowerLoss(power=2, scale="rate"),
    weights=Weights(half_life=None, availability_power=1),
)
assert round(result.data, 6) == 112.5
```

Choose `PowerLoss(power, scale)` for weighted absolute residuals, or
`Noise(sigma, phi, p)` for the AR(1) log-rate negative log likelihood. Both
fields of `Weights` are required. `half_life` uses the unit of age. Rejections raise
`invalid_statistical_input` or `numeric_range`. The
[specification](../specs/statistical-decline.md#loss-and-noise) defines every
term, and the [example](../examples/curve_objective.py) compares two curves.

The one-well statistical fit, its paths, its batches and `prior` were removed. For a range of future
volume use [`production.volume_prediction_interval`](python-api/production.md).

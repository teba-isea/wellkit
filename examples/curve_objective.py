"""Compare two synthetic decline curves with the same observations and weights."""

from math import log

from wellkit.statistical_decline import Observation, PowerLoss, Weights, objective


def main():
    # Age in days, rate in bbl/day. The second month was on stream half the time.
    rows = [Observation(age=0, rate=110, availability=1),
            Observation(age=100, rate=20, availability=0.5)]
    weights = Weights(half_life=None, availability_power=1)
    loss = PowerLoss(power=2, scale="rate")
    # theta = (level, duration, shape). shape 0 is b = 0.5, level - duration is
    # ln(q0), and D = exp(-duration) / (1 - b) per day.
    for q0 in (100, 110):
        theta = (log(q0) + log(100), log(100), 0)
        result = objective(theta, rows, loss=loss, weights=weights)
        print(f"q0 {q0} bbl/day | loss {result.data:.2f} (bbl/day)^2")


if __name__ == "__main__":
    main()

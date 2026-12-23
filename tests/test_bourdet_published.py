"""SPE-12777 Table 1, last 15 rows, against series.bourdet_derivative.

Bourdet, Ayoub and Pirard, "Use of Pressure Derivative in Well-Test
Interpretation", SPE Formation Evaluation 4(2), 293-302 (1989), Table 1. The
paper was not read: the rows come from docs/bourdet_validation.py of
https://github.com/petbox-dev/dca under the notice below.

MIT License

Copyright (c) 2020 David S. Fulford

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

from math import e, exp, log

import pytest

from wellkit import series

# elapsed hours, pressure change psi, derivative L=0, derivative L=0.1, superposition time
ROWS = (
    (16.00000, 767.99, 32.53602, 31.30233, -0.67199),
    (16.75000, 768.74, 34.84104, 31.89127, -0.64983),
    (17.50000, 769.48, 30.88607, 32.05207, -0.62914),
    (18.25000, 769.99, 33.73485, 31.26438, -0.60977),
    (19.00000, 770.73, 27.55673, 30.18581, -0.59158),
    (19.75000, 770.99, 23.34734, 30.37291, -0.57448),
    (20.50000, 771.49, 40.41950, 29.85512, -0.55836),
    (21.25000, 772.24, 39.06894, 29.75090, -0.54314),
    (22.25000, 772.74, 26.72085, 28.67977, -0.52413),
    (23.25000, 773.22, 21.23086, 28.48296, -0.50643),
    (24.25000, 773.48, 24.65156, 28.54120, -0.48991),
    (25.25000, 773.99, 33.76653, 28.71951, -0.47445),
    (26.25000, 774.49, 25.79328, 26.18140, -0.45995),
    (27.25000, 774.73, 23.98014, 31.10344, -0.44633),
    (28.50000, 775.23, 31.41352, 26.52348, -0.43041),
)


@pytest.mark.parametrize("length, column", [(0.0, 2), (0.1, 3)])
def test_published_table(length, column):
    ages = [row[4] for row in ROWS]
    computed = series.bourdet_derivative(
        [exp(x) for x in ages], [row[1] for row in ROWS],
        smoothing_decades=length / log(10),  # the paper's L is in natural log units
    )
    checked = 0
    for i in range(1, len(ROWS) - 1):
        # Only points whose whole stencil lies inside the copied rows. The block ends where
        # the table ends, so on the right the last row is the method's own fallback.
        left = i - 1 if not length else next(
            (j for j in range(i - 1, -1, -1) if ages[i] - ages[j] >= length), None)
        right = i + 1 if not length else next(
            (j for j in range(i + 1, len(ROWS)) if ages[j] - ages[i] >= length), len(ROWS) - 1)
        if left is None:
            continue
        before, after = ages[i] - ages[left], ages[right] - ages[i]
        low = after / (before + after) / before    # weight on each pressure difference
        high = before / (before + after) / after
        printed = ROWS[i][column]
        # Pressure printed to 0.005 psi, time to 0.000005, derivative to 0.000005.
        tolerance = (0.005 * (low + high + abs(high - low))
                     + abs(printed) * 0.00001 / min(before, after) + 0.000005)
        assert computed[i] == pytest.approx(printed, abs=tolerance), ROWS[i]
        checked += 1
    assert checked >= 5


def test_semilog_straight_line_gives_its_slope():
    # y = 3 ln t - 2, so dy/dln(t) = 3 at every sample and for every window.
    times = (1, e, e**2.5, e**3, e**5)
    for window in (0, 0.5, 100):
        derivative = series.bourdet_derivative(
            times, [3 * log(t) - 2 for t in times], smoothing_decades=window)
        assert derivative == pytest.approx([3] * 5, rel=1e-13)

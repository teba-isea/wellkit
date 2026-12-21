# Fractional-age decline baseline

The clean `teba-isea/wellkit-5r-decline` checkout at
`e2c95adf412e822f8fc67f2da5fc82e40594ea5f` pointed to
`https://github.com/teba-isea/wellkit`. After `uv sync --locked`,
`uv build --wheel` produced a wheel with SHA-256
`57ca69ea3b872c710751657d1e1958086bfe2c368b52a5ec51bbcfd2fd312046`.
The pinned P and T source trees and tests were read from their existing
5K inventory checkouts.

I installed the wheel in separate external environments and ran
`python -I /absolute/path/evaluation/evaluate_fractional_decline.py`
from the external directory. CPython 3.11.15 and 3.14.9 each imported
Wellkit from their own site-packages and exited with status 1 at
`AssertionError: base lacks PLE.rate_at_age`. This is the first
contract gap and stops subsequent checks on the base.

The existing `production_forecast.py` and `production_methods.py`
examples completed under the installed 3.11 wheel before editing.

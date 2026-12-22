# 5S baseline wheel

The baseline is Wellkit 0.6.0 from
`90dd2c5dc998c41b214ebbbfbae7c8edbb6fa14c`. The worktree was clean before
the build. The baseline wheel SHA-256 was
`dcccb231ea8258fe4f5c42735fc2dff97fd35db048abfebaa98997ec555ffbf8`.

Built after `uv sync --locked` with `uv build --wheel`. Installed normally
with dependencies into temporary environments outside the checkout.
`python -I production_forecast.py` and `python -I production_methods.py`
passed on CPython 3.11.15 and 3.14.9.

Copied `evaluate_robust_rate_time.py` to the external directory and ran
`python -I evaluate_robust_rate_time.py` on each interpreter. Both exited
with status 1 after confirming the site-packages import. Both rejected
the baseline for missing `RateTimeOptions`, `RansacControls`,
`fit_rate_time_window` and `eur_sensitivity`. The numerical checks require
those exports.

"""Detect overlapping allocation before adding pattern volumes."""

from datetime import date

from wellkit import patterns

month = date(2025, 1, 1)
source = patterns.CompletionVolume(month, "C", production=100, injection=200)
memberships = [
    patterns.Membership("C", group, month, None, 0.8, 0.1) for group in ("A", "B")
]
(balance,) = patterns.reconcile_monthly([source], memberships, volume_unit="m3")
print("Production residual:", balance.production_residual, balance.volume_unit)
print("Gross injection residual:", balance.injection_residual, balance.volume_unit)
print("Allocated injection losses:", balance.injection_loss, balance.volume_unit)

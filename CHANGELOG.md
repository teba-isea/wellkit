# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- Add explicit monthly persistence, recency-weighted exponential fitting, operating-hours scenarios, recent-rate projections with supplied coefficients and intervals from expired forecasts.

- Keep a calendar-day persistence reference when a monthly Arps fit is rejected with `production.compare_monthly_or_persistence`. The partial result includes the fit error, last observation and its age, and a review flag.
- Compare fitted and rescaled monthly oil forecasts with calendar-day persistence through `production.compare_monthly`. Inspect the last observed total, fitted volume, residual and scale factor.

- Forecast monthly oil production at an explicit cutoff, transfer cohorts to a common calendar and reconcile gross pattern allocations.
- Added a workflow catalog, runnable engineering examples and Wellkit Lab for comparing installations with a fixed synthetic protocol.
- Added the optional `geodesy` extra for the WGS84 backend.

### Changed

- Reject boolean monthly volumes in the selected fit window. Previously Python could treat a boolean as a measured number of barrels.

- Catalog checks follow active scientific contracts and their successors. CI runs the base revision's evaluator when available.
- Clarified the surface basis of the radial transient rate and the limits of calendar-based P50 comparisons.

### Fixed

- Keep representable exponential volumes when intermediate decay underflows at long forecast horizons.
- Monthly forecasts now preserve structured rejection codes across the production API and DCA Lab. Failed inner validations identify the affected policies. Historical reports remain readable.
- Reject boolean Arps parameters, malformed monthly volumes, unrepresentable calendar horizons and nonfinite projections with `WellkitError`. Exponential curves now handle very large integer decline rates like their floating-point equivalents.

## [0.3.2] - 2026-12-11

### Added

- Added a release workflow that builds and tests the wheel and publishes to PyPI with Trusted Publishing.
- Added English and Spanish contribution guides, a code of conduct, and a security policy.
- Added a Developer Certificate of Origin (DCO) sign-off check, Dependabot configuration, and issue and pull request templates.

### Changed

- Adopted the Apache License 2.0 and added a NOTICE file.
- Updated the English and Spanish installation guides for the first PyPI release.

### Removed

- Removed the repository's `TODO.md` file.

## [0.3.1] - 2026-12-10

### Changed

- Adopted uv for development, builds, and CI.
- Reorganized the English and Spanish guides around production forecasting, injection, and reservoir pressure.
- Updated the installation instructions to use the Wellkit repository.

## [0.3.0] - 2026-12-10

### Changed

- Renamed Petro Methods to Wellkit, including the eight public Python modules, examples, and bilingual guides.

[Unreleased]: https://github.com/teba-isea/wellkit/compare/v0.3.2...HEAD
[0.3.2]: https://github.com/teba-isea/wellkit/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/teba-isea/wellkit/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/teba-isea/wellkit/compare/v0.2.0...v0.3.0

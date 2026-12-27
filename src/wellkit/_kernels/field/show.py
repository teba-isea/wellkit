"""The text of a field answer: whole columns, at most 20 rows, what each status and note means."""

from collections import Counter

SHOWN = 20
# Cause columns that are 0 throughout, and words that are the same throughout, are said once.
CAUSES = tuple(f"{cause}_stb_day" for cause in (
    "pump_displacement", "speed", "efficiency", "rate_per_revolution", "water", "diluent", "downtime"))
REPEATED = ("computed", "rate_basis", "speed_from", "checks")

# The codes of ``notes``, in words. A code without an entry is printed as it is.
NOTES = {
    "gas_ratio_mismatch": "gas, oil and GOR of the test used do not agree",
    "negative_value": "a value of the test used, not a rate or its water cut, is below zero",
    "pressure_order": "a pressure of the test used is above one it cannot exceed",
    "impossible_test_left_out": "an impossible test was left out; suspect_tests says why",
    "last_test_outside_expected_range": "the test used does not fit the earlier ones: test again",
    "last_test_not_judged": "the test used could not be compared with earlier ones",
    "later_test_skipped": "a newer test has no usable value or speed (blank, or 0 or below)",
    "newer_test_left_out": "a newer test could not serve: the answer starts from an older one",
    "no_oil": "the latest test that measured oil read none: see the reason",
    "oil_below_zero": "the latest test that measured oil gives less than zero: correct it",
    "coverage_not_checked": "too little history to check that the range holds",
    "speed_changed": "the speed changed 10 % or more since the test",
    "own_well_in_range": "the range includes earlier misses of this well",
    "own_misses_left_out": "misses of this well from the date asked on were left out",
    "within_reading_error": "the change is at most twice its error: it may be noise",
    "oil_below_zero_left_out": "a test whose oil is below zero was left out: correct it",
    "efficiency_above_one": "a test lifted more than pump constant x speed: check the constant",
    "no_pump_constant": "no pump constant: pump and efficiency are one cause, rate_per_revolution",
    "diluent_injection_changed": "the two tests place the diluent differently",
    "diluent_injection_not_recorded": "set diluent_injection to get the causes",
    "downtime_not_seen": "no uptime on either test: lost running time is not in the change",
    "uptime_in_one_test_only": "uptime on one test only: lost running time is not in the change",
    "centre_outside_range": "the forecast lies outside its own range: past forecasts missed to one side",
    "past_coverage_outside_70_90": "the 80 % range did not hold on past forecasts",
    "past_coverage_one_phase": "the past forecasts were all issued in one phase of the quarter",
    "fewer_than_four_periods": "the range rests on fewer than four separate past periods",
    "wells_without_past": "some wells have no past forecast of their own",
    "predicted_not_measured": "gravities are computed, not measured",
    "shrinkage_ignored": "ideal volumes: slightly too little diluent is asked for",
    "already_above_target": "the crude is already lighter than the target",
    "limit_depends_on_inflow": "straight and curved inflow fall on two sides of the limit",
    "not_compared_with_past": "not compared with the well's earlier tests",
    "no_verdict_no_range_passed_its_test": "no yes or no: no range of the gain passed its test",
    "window_has_unmeasured_days": "volumes cover the measured days only: see unmeasured_days",
    "too_few_field_wells": "fewer than 5 other wells: baseline not corrected by the field",
    "liquid_gain_not_known": "a liquid rate is blank: no liquid gain",
    "downtime_not_separated": "calendar-day rates: downtime is inside them",
}


# Notes that say "do not take this row at face value"; the rest describe how it was made.
WARNINGS = {"last_test_outside_expected_range", "last_test_not_judged",
            "later_test_skipped", "newer_test_left_out", "efficiency_above_one", "within_reading_error",
            "no_oil", "oil_below_zero", "oil_below_zero_left_out",
            "gas_ratio_mismatch", "pressure_order", "negative_value", "impossible_test_left_out"}


def _number(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool) or not isinstance(value, float):
        return str(value)
    if value != value or value in (float("inf"), float("-inf")):
        return str(value)
    size = abs(value)
    if size >= 100:
        return f"{value:.0f}"
    if size >= 10:
        return f"{value:.1f}"
    return f"{value:.3g}"


def _table(rows: list[dict], columns: list[str]) -> list[str]:
    cells = [[_number(row[name]) for name in columns] for row in rows]
    widths = [max([len(name), *(len(line[i]) for line in cells)]) for i, name in enumerate(columns)]
    return ["  ".join(text.ljust(width) for text, width in zip(line, widths)).rstrip()
            for line in [columns, *cells]]


def _some(names: list[str]) -> str:
    unique = list(dict.fromkeys(names))
    return ", ".join(unique[:6]) + (f" and {len(unique) - 6} more" if len(unique) > 6 else "")


def _tally(records) -> Counter:
    """How many rows have each status. An ``ok`` row whose notes warn is not counted as ``ok``."""
    counts = Counter()
    for row in records:
        notes = set((row.get("notes") or "").split("; "))
        if row["status"] == "ok" and WARNINGS & notes:
            counts["ok with a warning (see notes)"] += 1
        else:
            counts.update(row["status"].split("; "))
    return counts


def render(title: str, about: tuple[str, ...], rows, total, used: dict) -> str:
    records = rows.to_dicts()
    wells = len({row["well"] for row in records})
    counts = _tally(records)
    what = "tests" if "date" in rows.columns and "test_date" not in rows.columns else "rows"
    lines = [title, f"{wells} well{'s' * (wells != 1)}, {len(records)} {what if len(records) != 1 else what[:-1]}: "
             + ", ".join(f"{n} {code}" for code, n in counts.most_common())]
    unmatched = used.get("names_matching_no_well")
    if unmatched:
        lines.append("WARNING, names that match no well of the tests (ignored): " + "; ".join(
            f"{table}: {', '.join(names)}" for table, names in unmatched.items()))
    lines += about
    if total is not None and len(total):
        totals = total.to_dicts()
        lines += ["", "total:", *_table(totals, [c for c in total.columns if c != "reason"])]
        for said in dict.fromkeys(row["reason"] for row in totals if row.get("reason")):
            lines.append(f"total: {said}")
    # A list of tests is long and mostly "ok": print those to look at, when there are any.
    listed_rows = records
    if what == "tests":
        listed_rows = [r for r in records if r["status"] not in ("ok", "not_compared")] or records
    shown = listed_rows[:SHOWN]
    blank, zero, same = [], [], {}
    for name in (n for n in rows.columns if n not in ("reason", "range_reason")):
        values = {row[name] for row in shown}
        if values <= {None}:
            blank.append(name)
        elif name in CAUSES and values <= {None, 0.0}:
            zero.append(name)
        elif name in REPEATED and len(values) == 1 and len(shown) > 1:
            same[name] = values.pop()
    hidden = {"reason", "range_reason", *blank, *zero, *same}
    columns = [name for name in rows.columns if name not in hidden]
    if "notes" in columns:      # beside the status, not after sixteen numbers
        columns.remove("notes")
        columns.insert(columns.index("status") + 1, "notes")
    lines += ["", *_table(shown, columns)]
    if len(shown) < len(records):
        lines.append(f"({len(shown)} of {len(records)} rows shown; .rows holds all)")
    if same:
        lines.append("(same in all rows shown: "
                     + ", ".join(f"{name}={value}" for name, value in same.items()) + ")")
    if zero:
        lines.append(f"(zero in these rows: {', '.join(zero)})")
    if blank:
        lines.append(f"(columns blank in these rows: {', '.join(blank)})")

    # Each reason once, with its wells; every status is explained, shown rows or not.
    reasons: dict[str, list[str]] = {}
    listed = {row["status"] for row in shown}
    for index, row in enumerate(listed_rows):
        if row["reason"] and (index < SHOWN or row["status"] not in listed):
            listed.add(row["status"])
            reasons.setdefault(row["reason"], []).append(row["well"])
    if reasons:
        lines += ["", "reasons:"]
        lines += [f"- {_some(names)}: {reason}" for reason, names in reasons.items()]
    codes = dict.fromkeys(code for part in (shown, [] if total is None else total.to_dicts())
                          for row in part for code in (row.get("notes") or "").split("; ") if code)
    meanings = [f"- {code}: {NOTES[code]}" for code in codes if code in NOTES]
    if meanings:
        lines += ["", "notes:", *meanings]
    lines += ["", "used: " + "; ".join(f"{key}={_value(value)}" for key, value in used.items()
                                       if value is not None and key != "names_matching_no_well")]
    return "\n".join(lines)


def _value(value) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k}: {_value(v)}" for k, v in value.items()) + "}"
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)

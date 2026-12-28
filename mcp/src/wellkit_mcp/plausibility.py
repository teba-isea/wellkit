"""Values that are accepted by the library but look like they are in another unit.

A warning never changes a result and never refuses it. It is given only where the value, read in the
unit of the field, is physically unusual and another common unit explains it. A value that is
ordinary in both units, such as a depth given in metres where feet are asked, cannot be seen here.
"""

# A nominal decline of 0.05 per day loses about 95 % of the rate in two months.
_DAILY_DECLINE_LIMIT = 0.05
_DECLINE_FIELDS = ("decline_per_day", "terminal_decline_per_day")


def warnings_for(value, path=""):
    """Warnings for a request as the client sent it, plain or in record envelopes."""
    found = []
    if type(value) is dict:
        if value.keys() == {"wellkit", "type", "data"}:
            return warnings_for(value["data"], path)
        for key, item in value.items():
            where = f"{path}.{key}" if path else str(key)
            if key in _DECLINE_FIELDS and type(item) in (int, float) and item > _DAILY_DECLINE_LIMIT:
                found.append({
                    "input": where, "value": item, "expected_unit": "1/d (nominal, per day)",
                    "likely_unit": "1/year",
                    "message": f"{item} per day is unusually steep. It looks like an annual rate: "
                               f"{item} per year is {item / 365.25:.6g} per day. Confirm with the user."})
            else:
                found += warnings_for(item, where)
    elif type(value) is list:
        for index, item in enumerate(value):
            found += warnings_for(item, f"{path}[{index}]")
    return found

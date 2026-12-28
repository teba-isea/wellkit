"""The four answers of the server, built from Wellkit's registry and ``wellkit.call``."""

import json
import math
import re
import unicodedata
from functools import cache
from importlib.resources import files
from inspect import getdoc

import wellkit
from wellkit._call import _binding
from wellkit._registry import OPERATIONS
from wellkit._units import unit_of
from wellkit.serialize import _export

from .plausibility import warnings_for
from .schema import check, defaults_taken, parameters, type_text, with_unit, wrap
from .terms import ASKS, GLOSSARY

_STOP = frozenset("""the an of to in is how what my for and with from at do can it on by if does this these
that are be me much many which when el la lo los las un una unos de del al en es que y o con sin por para
se su mi mis si le les me nos cual cuales cuanto cuantos cuanta como esta este estos estas ese esa
tengo quiero dan sale va fue son""".split())
_DIAGNOSTICS = ("diagnostics", "warnings", "outside_evaluated", "exclusions", "excluded")
_ASK = ("Ask the user for what is missing or wrong. Do not assume, estimate or default a value.")
EXPERIMENTAL = ("Experimental: its rules are not validated against field data and can change in any release. "
                "Say so with the result.")


@cache
def _bundled():
    return json.loads(files("wellkit_mcp").joinpath("notes.json").read_text(encoding="utf-8"))


def _maturity(name):
    return {"maturity": EXPERIMENTAL} if name in _bundled()["experimental"] else {}


@cache
def notes():
    data = _bundled()
    # Notes written from another release would describe other behaviour.
    if data["wellkit"] != wellkit.__version__:
        return {}
    return {name: {key: data["texts"][number] for key, number in note.items()}
            for name, note in data["operations"].items()}


def docstring(name):
    return getdoc(_export(name)) or ""


def summary(name):
    return " ".join(docstring(name).split("\n\n")[0].split())


def _words(text):
    """Lower-case stems without accents: the first six letters after a plural ``s``."""
    text = unicodedata.normalize("NFD", re.sub(r"([a-z])([A-Z])", r"\1 \2", text))
    text = "".join(letter for letter in text if not unicodedata.combining(letter)).lower()
    return [(word[:-1] if len(word) > 3 and word.endswith("s") else word)[:6]
            for word in re.findall(r"[a-z0-9]+", text) if len(word) > 1 and word not in _STOP]


@cache
def _index():
    index = {}
    for name, operation in OPERATIONS.items():
        head = set(_words(name))
        body = set(_words(" ".join((docstring(name), *operation.records,
                                    *(item[0] for item in parameters(name))))))
        index[name] = head, set(_words(ASKS.get(name, ""))), body
    return index


@cache
def _glossary():
    return {stem: _words(meaning) for word, meaning in GLOSSARY.items() for stem in _words(word)}


def find(question, limit=6):
    words = set(_words(question))
    words |= {extra for word in words for extra in _glossary().get(word, ())}
    index = _index()
    seen = {word: sum(any(word in part for part in parts) for parts in index.values()) for word in words}
    weight = {word: math.log(1 + len(index) / (1 + count)) for word, count in seen.items()}

    def score(head, asks, body):
        return sum(weight[word] * (3 * (word in asks) + 2 * (word in head) + (word in body))
                   for word in words)

    scores = sorted(((score(*parts), name) for name, parts in index.items()),
                    key=lambda pair: (-pair[0], pair[1]))
    matches = [{"operation": name, "does": summary(name)[:200],
                "required_inputs": [item for item, _, required, _ in parameters(name) if required]}
               for value, name in scores[:limit] if value > 0]
    return {"ok": True, "wellkit": wellkit.__version__, "matches": matches,
            "note": "Ranked by words, not by meaning. Read describe_operation before using one. "
                    "If none answers the question, say that Wellkit has no operation for it."}


def _shown(default):
    """A library default as JSON: itself, or its Python text for a record or a date."""
    return default if type(default) in (bool, int, float, str, type(None)) else repr(default)


def _left_out(signature, inputs):
    return {item: _shown(default) for item, _, required, default in signature
            if not required and item not in inputs}


def _unknown_operation(name):
    close = [item["operation"] for item in find(str(name).replace(".", " "), 3)["matches"]]
    refused = wellkit.call(name if type(name) is str else "", {})["error"]
    return {"ok": False, "wellkit": wellkit.__version__, "refused": refused, "closest": close}


def describe(name):
    if type(name) is not str or name not in OPERATIONS:
        return _unknown_operation(name)
    records = {}
    inputs = {}
    for item, hint, required, default in parameters(name):
        text = type_text(hint, name, item, records)
        inputs[item] = text if required else f"{text} (optional, library default {default!r})"
    note = notes().get(name, {})
    result = _binding(name)[1].get("return")
    output_records = {}
    for record in OPERATIONS[name].records if result is None else ():
        record = record if "." in record else f"{name.split('.')[0]}.{record}"
        type_text(_export(record), records=output_records, output=True)
    returns = (with_unit("value", name, "return") if result is None and not output_records
               else "see output_records" if result is None
               else type_text(result, name, "return", output_records, output=True))
    answer = {"ok": True, "operation": name, "contract": OPERATIONS[name].contract,
              "wellkit": wellkit.__version__, **_maturity(name), "description": docstring(name), "inputs": inputs,
              "input_records": records, "returns": returns,
              # A record already described as an input is not repeated.
              "output_records": {key: value for key, value in output_records.items() if key not in records}}
    answer["does_not_tell"] = note.get("does_not_tell") or "No bundled note. Read the description."
    answer["guide"] = note.get("guide") or "No bundled note."
    answer["sources"] = note.get("sources") or "No bundled source list for this operation."
    return answer


def check_inputs(name, inputs):
    if type(name) is not str or name not in OPERATIONS:
        return _unknown_operation(name)
    if type(inputs) is not dict:
        return {"ok": False, "wellkit": wellkit.__version__,
                "refused": {"code": "invalid_request", "field": "inputs",
                            "message": "inputs must be a JSON object"}}
    missing, unknown, invalid = check(name, inputs)
    ready = not (missing or unknown or invalid)
    answer = {"ok": True, "operation": name, "wellkit": wellkit.__version__,
              "structurally_complete": ready, "missing": missing, "unknown_inputs": unknown,
              "invalid": invalid,
              "left_to_library_default": _left_out(parameters(name), inputs),
              "not_checked": "Ranges, domains and contradictions between values are checked only by "
                             "run_operation."}
    if found := warnings_for(inputs):
        answer["warnings"] = found
    if not ready:
        answer["next"] = _ASK
    return _json_safe(answer)


def _plain(value):
    if type(value) is dict:
        if value.keys() == {"wellkit", "type", "data"}:
            return _plain(value["data"])
        return {key: _plain(item) for key, item in value.items()}
    if type(value) is list:
        return [_plain(item) for item in value]
    return value


def _walk(value, path, owner, field, units, found):
    """Collect the unit of each number and the diagnostics of an envelope or a plain value."""
    if type(value) is dict:
        if value.keys() == {"wellkit", "type", "data"}:
            data = value["data"]
            if type(data) is dict and value["type"] != "dict":
                for key, item in data.items():
                    where = f"{path}.{key}" if path else key
                    if key in _DIAGNOSTICS and item:
                        found[where] = _plain(item)
                    _walk(item, where, value["type"], key, units, found)
            else:
                _walk(data, path, owner, field, units, found)
        else:
            for key, item in value.items():
                _walk(item, f"{path}.{key}" if path else key, owner, field, units, found)
    elif type(value) is list:
        for item in value:
            _walk(item, f"{path}[]", owner, field, units, found)
    elif type(value) in (int, float) and (unit := unit_of(owner, field)):
        units[path or "value"] = unit


def _json_safe(answer):
    """Non-finite numbers cannot travel as JSON: show them as text."""
    try:
        json.dumps(answer, allow_nan=False)
        return answer
    except ValueError:
        return json.loads(json.dumps(answer), parse_constant=str)


def run(name, inputs):
    if type(name) is not str or name not in OPERATIONS:
        return _unknown_operation(name)
    signature = parameters(name) if type(inputs) is dict else []
    hints = {item: hint for item, hint, *_ in signature}
    try:
        request = ({key: wrap(value, hints.get(key)) for key, value in inputs.items()}
                   if type(inputs) is dict else inputs)
    except RecursionError:
        request = inputs
    response = wellkit.call(name, request)
    note = notes().get(name, {})
    answer = {"ok": response["ok"], "operation": name, "contract": response["operation"]["contract"],
              "wellkit": response["wellkit"], **_maturity(name), "method": summary(name), "inputs": inputs}
    input_units = {}
    if type(request) is dict:
        for key, item in request.items():
            _walk(item, key, name, key, input_units, {})
    answer["input_units"] = input_units
    if type(inputs) is dict and (warnings := warnings_for(inputs)):
        answer["warnings"] = warnings
    if response["ok"]:
        result = _plain(response["result"])
        units, found = {}, {}
        _walk(response["result"], "" if type(result) is dict else "value", name, "return", units, found)
        if type(result) is not dict:
            result = {"value": result}
        answer.update(result=result, units=units, diagnostics=found)
        answer["library_defaults_used"] = _left_out(signature, inputs)
        for key, item in request.items():
            answer["library_defaults_used"] |= {
                path: _shown(value) for path, value in defaults_taken(item, key).items()}
    else:
        answer["refused"] = response["error"]
        if type(inputs) is dict:
            missing, unknown, _ = check(name, inputs)
            answer.update(missing=missing, unknown_inputs=unknown)
        answer["next"] = _ASK
    limits = docstring(name)
    if note.get("does_not_tell"):
        limits += "\n\nWhat the module does not tell you:\n" + note["does_not_tell"]
    answer["documented_limits"] = (limits if len(limits) <= 2500 else
                                   limits[:2500] + " [cut: see describe_operation]")
    return _json_safe(answer)

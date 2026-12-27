"""One word, one meaning: a liquid rate name says whether injected diluent is in it."""
import inspect
import re
from dataclasses import fields, is_dataclass
from importlib import import_module

MODULES = ("changes", "quality", "pcp", "last_test", "well_allocation", "diluent_plan",
           "pump_choice", "pumped_test")
# Names published in 0.9.0, which keep their spelling.
RELEASED = {"surface_liquid_rate_stb_day"}
SAYS = re.compile("with_diluent|without_diluent|pumped_liquid")


def names():
    for module in MODULES:
        try:
            public = import_module(f"wellkit.{module}")
        except ModuleNotFoundError:
            continue
        for symbol in public.__all__:
            export = getattr(public, symbol)
            if is_dataclass(export):
                yield from (f"{module}.{symbol}.{f.name}" for f in fields(export))
            elif inspect.isfunction(export):
                yield from (f"{module}.{symbol}.{p}" for p in inspect.signature(export).parameters)


def test_no_name_is_just_gross():
    assert [n for n in names() if "gross" in n.rsplit(".", 1)[1]] == []


def test_every_liquid_rate_says_if_diluent_is_in_it():
    ambiguous = [n for n in names()
                 for last in [n.rsplit(".", 1)[1]]
                 if re.search("liquid.*(stb|bbl|rate)|_rate_stb|_rate_bbl", last)
                 and last not in RELEASED and not SAYS.search(last)
                 and not re.search("oil|water|diluent|gas|^rate_stb_day$|theoretical", last)]
    assert ambiguous == []

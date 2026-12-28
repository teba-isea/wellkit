"""The standard tables as plain data: one Column per column. No import of Polars.

Synonyms are compared after lower case, accents and punctuation are
removed and the unit is split off. One header matching two columns is refused, so the same synonym
in two columns of a table is deliberate: it says the header does not tell them apart.
"""
from typing import NamedTuple

class Column(NamedTuple):
    name: str
    type: str                 # text, date, month, time, number, yes_no
    required: bool = False
    unit: str | None = None   # the unit in the name
    low: float | None = None
    high: float | None = None
    synonyms: tuple = ()
    choices: tuple = ()

R = "stb/d"
WELL = Column("well", "text", True, synonyms=("pozo", "pozos", "nombre del pozo", "well", "well name"))
P = ("gauge", "absolute")
SPEED = Column("speed_rpm", "number", False, "rpm", 0, None, ("rpm", "velocidad", "speed", "vel"))
INTAKE = Column("intake_pressure_psi", "number", False, "psi", 0, None, ("pip", "presion de entrada", "intake pressure", "intake"))
BASIS = Column("pressure_basis", "text", choices=P)
TABLES = {
 "tests": (WELL,
  Column("date", "date", True, synonyms=("fecha", "fecha de prueba", "date", "test date")),
  Column("oil_rate_stb_day", "number", False, R, 0, None, ("bopd", "bnpd", "neta", "petroleo", "crudo", "oil", "net oil", "oil rate")),
  Column("water_rate_stb_day", "number", False, R, 0, None, ("bwpd", "bapd", "agua", "water", "water rate")),
  Column("diluent_rate_stb_day", "number", False, R, 0, None, ("diluente", "diluent", "nafta", "diluent rate")),
  Column("liquid_without_diluent_stb_day", "number", False, R, 0, None, ("bfpd", "bbpd", "bruta", "liquido", "liquid", "gross")),
  Column("liquid_with_diluent_stb_day", "number", False, R, 0, None, ("bfpd", "bbpd", "bruta", "liquido", "liquid", "gross")),
  Column("water_cut", "number", False, "fraction", 0, 1, ("ays", "corte de agua", "water cut", "wc", "bsw", "bs w")),
  SPEED, Column("displacement_bbl_day_per_rpm", "number", False, "bbl/d/rpm", 0, None, ("desplazamiento", "displacement")),
  INTAKE, BASIS, Column("water_cut_basis", "text", choices=("without_diluent", "with_diluent")),
  Column("diluent_injection", "text", choices=("below_pump", "above_pump")),
  Column("uptime_fraction", "number", False, "fraction", 0, 1),
  Column("gas_rate_mscf_day", "number", False, "mscf/d", 0, None, ("gas", "gas rate")),
  Column("gor_scf_stb", "number", False, "scf/stb", 0, None, ("rgp", "gor")),
  Column("volumetric_efficiency", "number", False, "fraction", 0, None, ("eficiencia volumetrica", "volumetric efficiency")),
  Column("pump_discharge_pressure_psi", "number", False, "psi", 0, None, ("pdp", "presion de descarga", "discharge pressure")),
  Column("reservoir_pressure_psi", "number", False, "psi", 0, None, ("presion de yacimiento", "reservoir pressure")),
  Column("casing_pressure_psi", "number", False, "psi", 0, None, ("chp", "presion de casing", "casing pressure")),
  Column("wellhead_pressure_psi", "number", False, "psi", 0, None, ("thp", "whp", "presion de cabezal", "wellhead pressure")),
  Column("valid", "yes_no", synonyms=("valida", "valid", "aceptada"))),
 "monthly": (WELL, Column("month", "month", True, synonyms=("mes", "fecha", "month", "date")),
  Column("oil_stb", "number", False, "stb", 0, None, ("petroleo", "crudo", "neta", "oil", "np mensual")),
  Column("water_stb", "number", False, "stb", 0, None, ("agua", "water")),
  Column("producing_days", "number", False, "days", 0, 31, ("dias", "dias producidos", "dias prod", "days on")),
  Column("complete", "yes_no")),
 "readings": (WELL, Column("time", "time", True, synonyms=("fecha", "fecha hora", "timestamp", "time")),
  SPEED, INTAKE, BASIS, Column("fluid_level_md_ft", "number", False, "ft", 0, None, ("nivel", "nivel de fluido", "fluid level", "nf"))),
 "pumps": (WELL, Column("installed_on", "date", True, synonyms=("fecha de instalacion", "instalacion", "installed", "run date")),
  Column("displacement_bbl_day_per_rpm", "number", False, "bbl/d/rpm", 0, None, ("desplazamiento", "displacement"))),
 "jobs": (WELL,
  Column("job_date", "date", True, synonyms=("fecha del trabajo", "fecha trabajo", "job date")),
  Column("job_end_date", "date", synonyms=("fin del trabajo", "job end date"))),
 "events": (WELL, Column("date", "date", True, synonyms=("fecha", "date")),
  Column("kind", "text", True, synonyms=("tipo", "evento", "kind", "event")),
  Column("end_date", "date", synonyms=("fecha fin", "end date"))),
 "wells": (WELL,
  Column("crude_api", "number", False, "api", None, None, ("api", "api crudo", "crude api")),
  Column("diluent_api", "number", False, "api", None, None, ("api diluente", "diluent api"))),
}
KEY = {"tests": ("well", "date"), "monthly": ("well", "month"), "readings": ("well", "time"), "pumps": ("well", "installed_on"), "wells": ("well",), "jobs": ("well", "job_date"), "events": ("well", "date", "kind")}
# written unit -> (standard unit, factor, implied pressure basis)
B = 6.289810770432105
UNITS = {"bpd": (R, 1, None), "bbl/d": (R, 1, None), "stb/d": (R, 1, None), "bls/d": (R, 1, None), "m3/d": (R, B, None),
 "bbl": ("stb", 1, None), "stb": ("stb", 1, None), "bls": ("stb", 1, None), "m3": ("stb", B, None), "mbbl": ("stb", 1000, None),
 "%": ("fraction", 0.01, None), "fraction": ("fraction", 1, None), "fraccion": ("fraction", 1, None), "rpm": ("rpm", 1, None), "api": ("api", 1, None), "mscf/d": ("mscf/d", 1, None), "mpcpd": ("mscf/d", 1, None), "scf/stb": ("scf/stb", 1, None), "pcn/bn": ("scf/stb", 1, None), "pcn/bbl": ("scf/stb", 1, None),
"bpd/rpm": ("bbl/d/rpm", 1, None), "bn": ("stb", 1, None),

 "psi": ("psi", 1, None), "psig": ("psi", 1, "gauge"), "lpcm": ("psi", 1, "gauge"), "lpc": ("psi", 1, None), "psia": ("psi", 1, "absolute"), "lpca": ("psi", 1, "absolute"),
 "bbl/d/rpm": ("bbl/d/rpm", 1, None), "ft": ("ft", 1, None), "pies": ("ft", 1, None), "m": ("ft", 1/0.3048, None), "days": ("days", 1, None), "dias": ("days", 1, None)}
UNIT_IN_NAME = {"bopd": "bpd", "bnpd": "bpd", "bwpd": "bpd", "bapd": "bpd", "bfpd": "bpd", "bbpd": "bpd", "rpm": "rpm", "dias": "days", "days on": "days", "dias producidos": "days", "dias prod": "days", "api": "api", "api crudo": "api", "api diluente": "api"}
MISSING = ("-", "--", "x", "s/d", "n/d", "n/a", "na", "nan", "null", "nd")

"""Every capability has a public route, and every kernel function is reachable."""
import ast
import importlib
import importlib.util
import inspect
import tomllib
import unittest
from pathlib import Path

import wellkit

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src/wellkit"
PUBLIC = (
    "production", "decline", "typewell", "series", "spatial", "patterns", "sweep",
    "fluids", "reservoir", "multiphase", "ratio_fit", "production_clock", "statistical_decline",
    "well", "tubing", "pcp", "diagnostics", "diluent",
    "waterflood", "rods", "viscosity", "changes", "diluent_plan", "well_allocation", "gas_deliverability",
    "quality", "heavy_oil", "pump_choice", "relative_permeability", "finite_aquifer", "last_test", "pumped_test",
    "forecast_range", "survey", "outcome", "field", "tables",
)

# Kernel functions no public module calls, with the reason they remain.
INTERNAL = {
    "wellkit._kernels.pvt.oil_transport.oil_transport":
        "Contract pvt-oil-transport, kept as the second route that checks the public oil state.",
    "wellkit._kernels.series.numerics.bisect_root":
        "Generic callback root finder used internally by numerical methods.",
    "wellkit._kernels.pvt.gas_composition.mix_kay":
        "Uncorrected Kay mixing feeds no checked Z route; first candidate to promote with Kareem Z.",
    "wellkit._kernels.patterns.anisotropy.radial_field":
        "Unscaled anisotropic field kept as the oracle that verifies the affine transform.",
    "wellkit._kernels.patterns.anisotropic_fronts.map_timed_paths":
        "Internal step of sweep.fronts, tested on its own.",
    "wellkit._kernels.patterns.multiwell_time.integrate_path":
        "Internal step of sweep.fronts; timing a hand-drawn path has no client use.",
    "wellkit._kernels.patterns.multiwell_time.velocity_at":
        "Pore velocity at a point, kept as an oracle for the timing tests.",
}

def _kernel_functions():
    found = {}
    for path in sorted((PACKAGE / "_kernels").rglob("*.py")):
        module = ".".join(path.relative_to(PACKAGE.parent).with_suffix("").parts)
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                found[f"{module}.{node.name}"] = path
    return found


def _imported(path, package):
    """Fully qualified kernel names that one source file imports or dereferences."""
    tree = ast.parse(path.read_text())
    names, aliases = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = importlib.util.resolve_name("." * node.level + (node.module or ""), package) \
                if node.level else node.module
            for alias in node.names:
                qualified = f"{base}.{alias.name}"
                names.add(qualified)
                aliases[alias.asname or alias.name] = qualified
        elif isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or alias.name] = alias.name
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and node.value.id in aliases:
            names.add(f"{aliases[node.value.id]}.{node.attr}")
    return names


class PublicSurfaceTests(unittest.TestCase):
    def test_public_modules_export_only_resolvable_public_names(self):
        for name in PUBLIC:
            module = importlib.import_module(f"wellkit.{name}")
            with self.subTest(module=name):
                self.assertTrue(module.__all__)
                for symbol in module.__all__:
                    self.assertFalse(symbol.startswith("_"), symbol)
                    self.assertTrue(hasattr(module, symbol), symbol)

    def test_specs_have_public_module_names_for_storage(self):
        specs = {
            "decline": ("Arps", "Duong", "SEPD", "PLE", "Segment", "Schedule", "LateBDF",
                        "Exponential", "Hyperbolic", "FreeB", "RateTimeFixedB", "RateTimeFreeB",
                        "LateFreeB", "RefinementControls", "RateCumulativeBounds"),
            "typewell": ("FirstValid", "Peak", "EventMonth", "Exact", "Previous", "Next",
                         "NextThenPrevious", "Linear"),
            "series": ("Sum", "Mean", "Min", "Max", "First", "Last", "Variance",
                       "StandardDeviation", "AbsoluteDeviation", "Linear", "Hold", "UnitConversion"),
            "spatial": ("IDW", "ThinPlate", "Kriging", "LinearVariogram", "SphericalVariogram"),
            "patterns": ("Sum", "Mean"),
            "sweep": ("Isotropic", "TraceControls", "TimingControls",
                      "EqualSeeds", "ExplicitWeights", "PermeabilityTensor", "RadialInjector"),
            "fluids": ("BlackOil", "DiluteLimit", "FirstDensity"),
            "reservoir": ("VerticalDisk", "VerticalRectangle", "HorizontalWell", "FracturedSlabs",
                          "FracturedRectangle", "ConstantProductivity", "FitStorage",
                          "FitProductivityAndStorage", "InfiniteAquifer", "SealedAquifer",
                          "RadialScales", "PressureInterval", "TabulatedOptions",
                          "InfiniteRadialAquifer"),
        }
        names = set()
        for name, symbols in specs.items():
            module = importlib.import_module(f"wellkit.{name}")
            for symbol in symbols:
                with self.subTest(module=name, symbol=symbol):
                    self.assertIn(symbol, module.__all__)
                    cls = getattr(module, symbol)
                    self.assertEqual(cls.__module__, module.__name__)
                    name_for_storage = f"{cls.__module__}.{cls.__qualname__}"
                    self.assertNotIn(name_for_storage, names)
                    names.add(name_for_storage)

    def test_one_exception_type(self):
        self.assertTrue(issubclass(wellkit.WellkitError, ValueError))
        for name in PUBLIC:
            module = importlib.import_module(f"wellkit.{name}")
            for symbol in module.__all__:
                value = getattr(module, symbol)
                if isinstance(value, type) and issubclass(value, Exception):
                    self.assertTrue(issubclass(value, wellkit.WellkitError), symbol)

    def test_catalog_covers_the_public_workflows_and_contracts(self):
        specs = ROOT / "specs"
        catalog = tomllib.loads((specs / "catalog.toml").read_text())
        self.assertEqual(catalog["schema"], 1)
        active = set()
        modules = set()
        registered = set()
        for name, workflow in catalog["workflows"].items():
            with self.subTest(workflow=name):
                self.assertTrue(workflow["contracts"])
                active.update(workflow["contracts"])
                if "example" in workflow:
                    self.assertTrue((ROOT / workflow["example"]).is_file())
                self.assertTrue(workflow["routes"])
                for route in workflow["routes"]:
                    module, symbol = route.split(".")
                    modules.add(module)
                    registered.add(route)
                    self.assertIn(symbol, importlib.import_module(f"wellkit.{module}").__all__)
        self.assertEqual(modules, set(PUBLIC))
        for name in PUBLIC:
            public = importlib.import_module(f"wellkit.{name}")
            for symbol in public.__all__:
                if inspect.isfunction(getattr(public, symbol)):
                    self.assertIn(f"{name}.{symbol}", registered)
        retired = catalog["superseded"]
        self.assertTrue(active.isdisjoint(retired))
        self.assertLessEqual(set(retired.values()), active)
        self.assertEqual(active | retired.keys(),
                         {p.stem for p in specs.glob("*.md")} - {"index", "template"})

    def test_every_kernel_function_is_reachable_or_documented_internal(self):
        functions = _kernel_functions()
        public_uses = set()
        for name in PUBLIC:
            public_uses |= _imported(PACKAGE / f"{name}.py", "wellkit")
        kernel_uses = set()
        for path in (PACKAGE / "_kernels").rglob("*.py"):
            package = ".".join(path.relative_to(PACKAGE.parent).with_suffix("").parts[:-1])
            kernel_uses |= _imported(path, package)
        orphans = sorted(set(functions) - public_uses - kernel_uses - set(INTERNAL))
        self.assertEqual(orphans, [])
        self.assertEqual(sorted(set(INTERNAL) - set(functions)), [], "stale INTERNAL entries")


if __name__ == "__main__":
    unittest.main()

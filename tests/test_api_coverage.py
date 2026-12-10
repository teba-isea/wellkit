"""Every capability has a public route, and every kernel function is reachable."""
import ast
import importlib
import importlib.util
import re
import unittest
from pathlib import Path

import petro_methods

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src/petro_methods"
PUBLIC = ("decline", "typewell", "series", "spatial", "patterns", "sweep", "fluids", "reservoir")

# TODO.md capability text -> public routes that provide it.
ROUTES = {
    'Arps exponencial mensual para petróleo (primer porte): serie, ajuste por volumen mensual y pronóstico.':
        ('decline.fit_monthly', 'decline.Exponential', 'decline.forecast'),
    'Arps hiperbólico.':
        ('decline.fit_monthly', 'decline.Hyperbolic', 'decline.FreeB'),
    'Arps armónico.':
        ('decline.fit_monthly', 'decline.Hyperbolic'),
    'Pronóstico Duong.':
        ('decline.Duong', 'decline.forecast'),
    'Pronóstico SEPD (exponencial estirada).':
        ('decline.SEPD', 'decline.forecast'),
    'Pronóstico PLE (exponencial de ley de potencia).':
        ('decline.PLE', 'decline.forecast'),
    'Ajuste clásico tasa–tiempo en las familias y restricciones cotejadas.':
        ('decline.fit_rate_time',),
    'Ajuste clásico tasa–acumulado en los casos definidos y cotejados.':
        ('decline.fit_rate_cumulative',),
    'Conversión entre declinación nominal y efectiva con intervalo explícito.':
        ('decline.nominal_to_effective', 'decline.effective_to_nominal'),
    'Anclaje y reanclaje de una curva al histórico.':
        ('decline.reanchor', 'decline.scale_to_rate', 'decline.scale_to_monthly_volume'),
    'Pronóstico Arps por tramos de calendario.':
        ('decline.Schedule', 'decline.Segment', 'decline.forecast'),
    'Corte de un pronóstico por límites de tasa, tiempo o acumulado, según el caso definido.':
        ('decline.forecast_to_limits',),
    'Resta celda a celda de grillas alineadas.':
        ('spatial.subtract',),
    'Remuestreo bilineal a los centros de una grilla destino.':
        ('spatial.resample_bilinear',),
    'Interpolación por distancia inversa (IDW), con reglas de vecindad y radio explícitas.':
        ('spatial.interpolate', 'spatial.IDW'),
    'Interpolación por spline de placa delgada, con política de selección de vecinos explícita.':
        ('spatial.interpolate', 'spatial.ThinPlate'),
    'Kriging ordinario con semivariograma lineal.':
        ('spatial.interpolate', 'spatial.Kriging', 'spatial.LinearVariogram'),
    'Kriging ordinario con semivariograma esférico en los casos cotejados.':
        ('spatial.interpolate', 'spatial.Kriging', 'spatial.SphericalVariogram'),
    'Máscara poligonal con huecos aplicada a una grilla.':
        ('spatial.mask_centers',),
    'Trazado de curvas de nivel con cierre de líneas y huecos sin datos.':
        ('spatial.contours',),
    'Intersección de polígonos.':
        ('spatial.overlay',),
    'Unión de polígonos.':
        ('spatial.overlay',),
    'Diferencia de polígonos.':
        ('spatial.overlay',),
    'Diferencia simétrica de polígonos.':
        ('spatial.overlay',),
    'Área geométrica de un polígono.':
        ('spatial.polygon_area',),
    'Área de cobertura válida de una superficie dentro de un polígono.':
        ('spatial.coverage_integral',),
    'Integral de una superficie en un polígono con celdas parciales y huecos.':
        ('spatial.coverage_integral',),
    'Asignación mensual de completaciones a patrones por vigencia.':
        ('patterns.assign_monthly',),
    'Reparto de producción e inyección por factor y pérdida de inyección.':
        ('patterns.allocate_monthly',),
    'Combinación y filtrado explícitos de conjuntos de patrones dentro del alcance cotejado.':
        ('patterns.select_pattern', 'patterns.union', 'patterns.intersect', 'patterns.filter_completions'),
    'Suma mensual por patrón.':
        ('patterns.aggregate_monthly', 'patterns.Sum'),
    'Promedio mensual por patrón con tratamiento del cero explícito.':
        ('patterns.aggregate_monthly', 'patterns.Mean'),
    'Geometría de patrones: contornos, áreas y distancias.':
        ('patterns.planar_geometry', 'patterns.geodesic_geometry'),
    'Líneas de corriente de un barrido productor–inyector.':
        ('sweep.trace',),
    'Frentes de avance del barrido a tiempos solicitados.':
        ('sweep.fronts',),
    'Factores de reparto productor–inyector a partir del barrido.':
        ('sweep.seed_outcomes', 'sweep.allocate', 'sweep.isolated_radial_partition'),
    'Correlaciones PVT de petróleo en los dominios cotejados.':
        ('fluids.oil', 'fluids.oil_bubblepoint', 'fluids.oil_equilibrium'),
    'Correlaciones PVT de agua en los dominios cotejados.':
        ('fluids.water',),
    'Propiedades de gas a partir de gravedad específica.':
        ('fluids.gas_from_gravity',),
    'Propiedades de gas por composición, con impurezas en los rangos cotejados.':
        ('fluids.gas_from_composition', 'fluids.binary_gas_viscosity'),
    'Pronóstico físico para geometría vertical en los casos cotejados.':
        ('reservoir.forecast', 'reservoir.VerticalDisk', 'reservoir.VerticalRectangle'),
    'Pronóstico físico para geometría fracturada en los casos cotejados.':
        ('reservoir.forecast', 'reservoir.FracturedSlabs', 'reservoir.FracturedRectangle'),
    'Pronóstico físico para geometría horizontal en los casos cotejados.':
        ('reservoir.forecast', 'reservoir.HorizontalIsotropic', 'reservoir.HorizontalAnisotropic', 'reservoir.HorizontalPartial'),
    'Evaluación con cronograma de presión fluyente por escalones.':
        ('reservoir.schedule',),
    'Evaluación con cronograma de presión fluyente por tramos lineales.':
        ('reservoir.schedule',),
    'Balance de materiales en régimen pseudoestacionario (PSS_MB).':
        ('reservoir.forecast', 'reservoir.ConstantProductivity', 'reservoir.forecast_tabulated'),
    'Ajuste de curvas tipo físicas con parámetros y geometría explícitos.':
        ('reservoir.fit',),
    'Fetkovich en régimen tardío.':
        ('decline.fit_late', 'decline.late_from_match', 'decline.LateBDF'),
    'Fetkovich en régimen transitorio.':
        ('reservoir.radial_rate', 'reservoir.radial_surface_rate', 'reservoir.radial_mean_rate'),
    'Respuesta adimensional del acuífero (Wd) en los casos cotejados.':
        ('reservoir.aquifer_response',),
    'Alineación de históricos mensuales por primera observación válida.':
        ('typewell.align',),
    'Alineación por pico de producción.':
        ('typewell.align',),
    'Alineación por fecha de evento suministrada.':
        ('typewell.align',),
    'Normalización por factor fijo por completación.':
        ('typewell.align',),
    'Percentiles mensuales de excedencia P10/P50/P90 con cobertura mínima.':
        ('typewell.monthly_percentiles',),
    'Distribución acumulada empírica de una muestra.':
        ('typewell.empirical_cdf',),
    'Ajuste normal de la distribución acumulada.':
        ('typewell.fit_normal_cdf',),
    'Relleno de eventos numéricos en el alcance mensual documentado.':
        ('typewell.fill_events',),
    'Pronóstico de la serie P50 con el motor de declinación.':
        ('typewell.forecast_p50',),
    'Agrupación de observaciones por períodos calendario.':
        ('series.group_observations',),
    'Desplazamiento y diferencia entre fechas calendario.':
        ('series.shift_date', 'series.difference_dates'),
    'Tiempo transcurrido en días y meses, sin comprimir huecos.':
        ('series.elapsed_time',),
    'Normalización de volumen a tasa por días calendario.':
        ('series.average_daily_rate',),
    'Escalado y conversión de unidades de series con factores explícitos.':
        ('series.scale_series', 'series.convert_series'),
    'Suma y promedio móviles sobre ventanas explícitas.':
        ('series.moving_reduce',),
    'Reducciones por período: suma, promedio, extremos y primer/último valor.':
        ('series.reduce_periods',),
    'Reducciones acumuladas y reinicio explícito de acumuladores.':
        ('series.cumulative_reduce',),
    'Medidas de dispersión sobre series: varianza, desviación estándar y desviación absoluta.':
        ('series.reduce_values',),
    'Correlación de series con observaciones emparejadas.':
        ('series.pearson',),
    'Suma y promedio entre series con columnas explícitas.':
        ('series.combine_columns',),
    'Selección de observaciones por posición o fecha sobre una serie ya resuelta.':
        ('series.select_positions', 'series.select_dates'),
    'Cambio absoluto y porcentual entre observaciones.':
        ('series.observation_change',),
    'Interpolación de series con pares XY explícitos.':
        ('series.interpolate',),
    'Evaluación de series escalonadas.':
        ('series.interpolate',),
    'Integración de área bajo una serie.':
        ('series.integrate',),
    'Búsqueda de raíz con función e intervalo explícitos.':
        (),
    'Ajuste de curvas sobre datos explícitos en las familias cotejadas.':
        ('series.fit_polynomial',),
    'Cálculo de calidad del ajuste (R²) sin estado de sesión.':
        ('series.r_squared',),
    'Descuento de flujos con período y tasa explícitos.':
        ('series.discount_flows',),
}

# Kernel functions no public module calls, with the reason they remain.
INTERNAL = {
    "petro_methods._kernels.series.numerics.bisect_root":
        "Generic callback root finder; a callable cannot travel in a client job payload.",
    "petro_methods._kernels.pvt.gas_composition.mix_kay":
        "Uncorrected Kay mixing feeds no checked Z route; first candidate to promote with Kareem Z.",
    "petro_methods._kernels.patterns.anisotropy.radial_field":
        "Unscaled anisotropic field kept as the oracle that verifies the affine transform.",
    "petro_methods._kernels.patterns.anisotropic_fronts.map_timed_paths":
        "Internal step of sweep.fronts, tested on its own.",
    "petro_methods._kernels.patterns.multiwell_time.integrate_path":
        "Internal step of sweep.fronts; timing a hand-drawn path has no client use.",
    "petro_methods._kernels.patterns.multiwell_time.velocity_at":
        "Pore velocity at a point, kept as an oracle for the timing tests.",
}

# Capabilities deliberately without a public route, with the reason.
NOT_PUBLIC = {
    "Búsqueda de raíz con función e intervalo explícitos.":
        "Needs a Python callback; kept internal as bisect_root.",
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
            module = importlib.import_module(f"petro_methods.{name}")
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
            "sweep": ("Isotropic", "Anisotropic", "TraceControls", "TimingControls",
                      "EqualSeeds", "ExplicitWeights", "PermeabilityTensor", "RadialInjector"),
            "fluids": ("BlackOil", "DiluteLimit", "FirstDensity"),
            "reservoir": ("VerticalDisk", "VerticalRectangle", "HorizontalIsotropic",
                          "HorizontalAnisotropic", "HorizontalPartial", "FracturedSlabs",
                          "FracturedRectangle", "ConstantProductivity", "FitStorage",
                          "FitProductivityAndStorage", "InfiniteAquifer", "SealedAquifer",
                          "RadialScales", "ScheduleUnits"),
        }
        names = set()
        for name, symbols in specs.items():
            module = importlib.import_module(f"petro_methods.{name}")
            for symbol in symbols:
                with self.subTest(module=name, symbol=symbol):
                    self.assertIn(symbol, module.__all__)
                    cls = getattr(module, symbol)
                    self.assertEqual(cls.__module__, module.__name__)
                    name_for_storage = f"{cls.__module__}.{cls.__qualname__}"
                    self.assertNotIn(name_for_storage, names)
                    names.add(name_for_storage)

    def test_one_exception_type(self):
        self.assertTrue(issubclass(petro_methods.PetroMethodsError, ValueError))
        for name in PUBLIC:
            module = importlib.import_module(f"petro_methods.{name}")
            for symbol in module.__all__:
                value = getattr(module, symbol)
                if isinstance(value, type) and issubclass(value, Exception):
                    self.assertTrue(issubclass(value, petro_methods.PetroMethodsError), symbol)

    def test_every_capability_has_a_public_route(self):
        capabilities = re.findall(r"^- \[x\] \[(.+?)\]\(", (ROOT / "TODO.md").read_text(), re.M)
        self.assertEqual(len(capabilities), len(set(capabilities)))
        self.assertEqual(sorted(capabilities), sorted(ROUTES))
        for capability, routes in ROUTES.items():
            self.assertEqual(not routes, capability in NOT_PUBLIC, capability)
            for route in routes:
                module, symbol = route.rsplit(".", 1)
                with self.subTest(capability=capability, route=route):
                    self.assertIn(module, PUBLIC)
                    self.assertIn(symbol, importlib.import_module(f"petro_methods.{module}").__all__)

    def test_every_kernel_function_is_reachable_or_documented_internal(self):
        functions = _kernel_functions()
        public_uses = set()
        for name in PUBLIC:
            public_uses |= _imported(PACKAGE / f"{name}.py", "petro_methods")
        kernel_uses = set()
        for path in (PACKAGE / "_kernels").rglob("*.py"):
            package = ".".join(path.relative_to(PACKAGE.parent).with_suffix("").parts[:-1])
            kernel_uses |= _imported(path, package)
        orphans = sorted(set(functions) - public_uses - kernel_uses - set(INTERNAL))
        self.assertEqual(orphans, [])
        self.assertEqual(sorted(set(INTERNAL) - set(functions)), [], "stale INTERNAL entries")


if __name__ == "__main__":
    unittest.main()

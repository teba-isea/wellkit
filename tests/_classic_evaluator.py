"""Run the frozen classic production evaluator with separate phase deadlines."""

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from time import monotonic, sleep


_IMPORTS = "import wellkit\nimport scipy.optimize\n"
_CHILD = """
import runpy
import sys
from pathlib import Path

script, ready = sys.argv[1:]
sys.argv[:] = [script]
Path(ready).touch()
if sys.stdin.buffer.read(1) != b"G":
    raise SystemExit("evaluator did not receive calculation start")
runpy.run_path(script, run_name="__main__")
"""


@dataclass(frozen=True)
class EvaluatorRun:
    returncode: int
    stdout: str
    stderr: str
    startup_seconds: float
    calculation_seconds: float | None

    def diagnostics(self):
        timing = f"startup/imports {self.startup_seconds:.3f}s"
        if self.calculation_seconds is not None:
            timing += f", calculation {self.calculation_seconds:.3f}s"
        return f"{timing}, exit {self.returncode}\nstdout:\n{self.stdout}\nstderr:\n{self.stderr}"


class EvaluatorTimeout(TimeoutError):
    def __init__(self, phase, limit, run):
        self.phase = phase
        self.run = run
        super().__init__(f"evaluator {phase} exceeded {limit:g}s\n{run.diagnostics()}")


def run_classic_evaluator(script, cwd, *, startup_timeout=60, calculation_timeout=30,
                          startup_code=_IMPORTS):
    """Load dependencies in a fresh child, then give the evaluator its own budget."""
    with (TemporaryDirectory(dir=cwd) as folder,
          TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as stdout,
          TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as stderr):
        ready = Path(folder).resolve() / "imports-complete"
        started = monotonic()
        process = subprocess.Popen(
            [sys.executable, "-I", "-u", "-X", "utf8", "-c", startup_code + "\n" + _CHILD,
             str(Path(script).resolve()), str(ready)],
            cwd=cwd, stdin=subprocess.PIPE, stdout=stdout, stderr=stderr,
        )
        deadline = started + startup_timeout
        phase, limit = None, None
        calculation_started = None
        try:
            # A separate marker keeps evaluator stdout and stderr intact. The child
            # waits on stdin so no calculation can run under the startup budget.
            while process.poll() is None and not ready.exists():
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                sleep(min(.01, remaining))
            startup_seconds = monotonic() - started
            if process.poll() is None:
                if startup_seconds >= startup_timeout:
                    phase, limit = "startup/imports", startup_timeout
                else:
                    calculation_started = monotonic()
                    try:
                        process.communicate(b"G", timeout=calculation_timeout)
                    except subprocess.TimeoutExpired:
                        phase, limit = "calculation", calculation_timeout
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            process.stdin.close()

        calculation_seconds = None if calculation_started is None else monotonic() - calculation_started
        stdout.seek(0)
        stderr.seek(0)
        run = EvaluatorRun(process.returncode, stdout.read(), stderr.read(),
                           startup_seconds, calculation_seconds)
        if phase is not None:
            raise EvaluatorTimeout(phase, limit, run)
        return run

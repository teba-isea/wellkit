"""Score an Arps curve against observed rates under a declared loss and weighting."""

from ._kernels.statistical_loss import Loss, Noise, Observation, PowerLoss, Weights, objective
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._removed import refuses_removed_arguments as _refuses_removed_arguments
from ._boundary import public as _public

__stability__ = "stable"

__all__ = ["Loss", "Noise", "Observation", "PowerLoss", "Weights", "objective"]

objective = _refuses_removed_arguments("statistical_decline.objective")(objective)

for _record in (Observation, Noise, PowerLoss, Weights, Loss):
    _record.__module__ = __name__

_public(__name__)


def __getattr__(name):
    _refuse_removed_attribute(__name__, name)

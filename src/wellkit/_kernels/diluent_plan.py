"""Arithmetic of a diluent balance over several wells. No validation here."""


def pool_density(densities: list[float], masses: list[float]) -> float:
    """Density of streams mixed at 60 F, adding their volumes (mass / density)."""
    return sum(masses) / sum(mass / density for mass, density in zip(masses, densities))


def proportional_shares(needs: list[float], total: float) -> list[float]:
    """``total`` split in proportion to ``needs``, whose sum must be positive."""
    whole = sum(needs)
    return [total * (need / whole) for need in needs]

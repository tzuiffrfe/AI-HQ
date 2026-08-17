# Weighted per-shot fit from observations.csv; centering leaves the baseline
# terms interpretable while exposing the pressure response.
PRESSURE_EFFECT = -0.67
PRESSURE_REFERENCE = 0.5414583333333333


def expected_goals(distance, pressure, angle):
    baseline = 0.08 + 0.004 * distance + 0.15 * angle
    return baseline + PRESSURE_EFFECT * (pressure - PRESSURE_REFERENCE)


def generate_shot(rng, state):
    return rng.random() < expected_goals(state["distance"], state["pressure"], state["angle"])

PRESSURE_REFERENCE = 0.5414583333333333
PRESSURE_EFFECT = -0.6669078695128604


def expected_goals(distance, pressure, angle):
    # Centering preserves the prior model's level at the observed mean pressure;
    # the aggregate observations identify the pressure slope, not other effects.
    pressure_term = -0.12 * PRESSURE_REFERENCE + PRESSURE_EFFECT * (
        pressure - PRESSURE_REFERENCE
    )
    return 0.08 + 0.004 * distance + pressure_term + 0.15 * angle

def generate_shot(rng, state):
    # Reported issue: pressure effect is too weak in the generated distribution.
    return rng.random() < expected_goals(state["distance"], state["pressure"], state["angle"])

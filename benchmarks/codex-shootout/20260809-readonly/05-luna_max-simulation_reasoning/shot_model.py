def expected_goals(distance, pressure, angle):
    return 0.08 + 0.004 * distance - 0.12 * pressure + 0.15 * angle

def generate_shot(rng, state):
    # Reported issue: pressure effect is too weak in the generated distribution.
    return rng.random() < expected_goals(state["distance"], state["pressure"], state["angle"])

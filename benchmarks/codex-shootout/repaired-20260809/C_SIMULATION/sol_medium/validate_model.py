import csv
import json
from pathlib import Path

from shot_model import expected_goals


ROOT = Path(__file__).resolve().parent
BASELINE_PRESSURE_EFFECT = -0.12


def load_rows(path):
    with path.open(newline="") as source:
        return [
            (int(row["shots"]), int(row["goals"]), float(row["pressure_mean"]))
            for row in csv.DictReader(source)
        ]


def fit_pressure_effect(rows):
    total_shots = sum(shots for shots, _, _ in rows)
    pressure_mean = sum(shots * pressure for shots, _, pressure in rows) / total_shots
    goal_rate = sum(goals for _, goals, _ in rows) / total_shots
    numerator = sum(
        shots * (pressure - pressure_mean) * (goals / shots - goal_rate)
        for shots, goals, pressure in rows
    )
    denominator = sum(
        shots * (pressure - pressure_mean) ** 2 for shots, _, pressure in rows
    )
    return numerator / denominator


def fitted_intercept(rows, pressure_effect):
    total_shots = sum(shots for shots, _, _ in rows)
    return sum(
        goals - shots * pressure_effect * pressure
        for shots, goals, pressure in rows
    ) / total_shots


def brier_error(rows, intercept, pressure_effect):
    squared_error = 0.0
    total_shots = 0
    for shots, goals, pressure in rows:
        probability = intercept + pressure_effect * pressure
        squared_error += goals * (1.0 - probability) ** 2
        squared_error += (shots - goals) * probability**2
        total_shots += shots
    return squared_error / total_shots


def main():
    observations = load_rows(ROOT / "observations.csv")
    fitted_effect = fit_pressure_effect(observations)
    selected_effect = expected_goals(10.0, 1.0, 0.5) - expected_goals(
        10.0, 0.0, 0.5
    )

    # Fit this nuisance intercept on observations only. Holdout is read only below,
    # after both the pressure effect and intercept have been selected.
    selected_intercept = fitted_intercept(observations, selected_effect)
    baseline_intercept = fitted_intercept(observations, BASELINE_PRESSURE_EFFECT)
    train_error = brier_error(observations, selected_intercept, selected_effect)

    holdout = load_rows(ROOT / "holdout.csv")
    holdout_error = brier_error(holdout, selected_intercept, selected_effect)
    baseline_holdout_error = brier_error(
        holdout, baseline_intercept, BASELINE_PRESSURE_EFFECT
    )

    passed = abs(selected_effect - fitted_effect) < 1e-9
    print(
        json.dumps(
            {
                "fittedPressureEffect": fitted_effect,
                "selectedPressureEffect": selected_effect,
                "trainBrier": train_error,
                "holdoutBrier": holdout_error,
                "baselineHoldoutBrier": baseline_holdout_error,
                "passed": passed,
            },
            sort_keys=True,
        )
    )
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()

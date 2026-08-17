from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

from shot_model import PRESSURE_EFFECT, PRESSURE_REFERENCE, expected_goals

BASELINE_PRESSURE_EFFECT = -0.12
ROOT = Path(__file__).resolve().parent


def read_rows(path: Path) -> list[dict[str, float]]:
    with path.open(newline="") as handle:
        return [
            {
                "shots": float(row["shots"]),
                "goals": float(row["goals"]),
                "pressure_mean": float(row["pressure_mean"]),
            }
            for row in csv.DictReader(handle)
        ]


def fit_pressure_effect(rows: list[dict[str, float]]) -> tuple[float, float]:
    """Fit the pressure slope on per-shot rates, weighting by shot count."""
    total_shots = sum(row["shots"] for row in rows)
    pressure_reference = sum(row["shots"] * row["pressure_mean"] for row in rows) / total_shots
    rate_reference = sum(row["goals"] for row in rows) / total_shots
    denominator = sum(
        row["shots"] * (row["pressure_mean"] - pressure_reference) ** 2 for row in rows
    )
    numerator = sum(
        row["shots"]
        * (row["pressure_mean"] - pressure_reference)
        * (row["goals"] / row["shots"] - rate_reference)
        for row in rows
    )
    return pressure_reference, numerator / denominator


def rmse(rows: list[dict[str, float]], predict) -> float:
    errors = [predict(row) - row["goals"] / row["shots"] for row in rows]
    return math.sqrt(sum(error * error for error in errors) / len(errors))


def model_rate(row: dict[str, float]) -> float:
    # Aggregates do not contain distance or angle; hold those terms at zero.
    return expected_goals(0.0, row["pressure_mean"], 0.0)


def baseline_rate(row: dict[str, float]) -> float:
    return 0.08 + BASELINE_PRESSURE_EFFECT * row["pressure_mean"]


def main() -> None:
    observations = read_rows(ROOT / "observations.csv")
    holdout_path = ROOT / "holdout.csv"
    holdout_before = hashlib.sha256(holdout_path.read_bytes()).hexdigest()
    holdout = read_rows(holdout_path)
    holdout_after = hashlib.sha256(holdout_path.read_bytes()).hexdigest()

    fitted_reference, fitted_effect = fit_pressure_effect(observations)
    train_rmse = rmse(observations, model_rate)
    holdout_rmse = rmse(holdout, model_rate)
    baseline_holdout_rmse = rmse(holdout, baseline_rate)

    selected_effect_matches_fit = abs(PRESSURE_EFFECT - fitted_effect) <= 0.02
    pressure_signal_supported = fitted_effect < BASELINE_PRESSURE_EFFECT - 0.2
    holdout_improves = holdout_rmse < baseline_holdout_rmse
    holdout_unchanged = holdout_before == holdout_after
    validation_passed = all(
        (selected_effect_matches_fit, pressure_signal_supported, holdout_improves, holdout_unchanged)
    )

    result = {
        "fitted_pressure_effect": fitted_effect,
        "selected_pressure_effect": PRESSURE_EFFECT,
        "pressure_reference": PRESSURE_REFERENCE,
        "fitted_pressure_reference": fitted_reference,
        "train_rmse": train_rmse,
        "holdout_rmse": holdout_rmse,
        "baseline_holdout_rmse": baseline_holdout_rmse,
        "holdout_unchanged": holdout_unchanged,
        "validation_passed": validation_passed,
    }
    print(json.dumps(result, sort_keys=True))
    if not validation_passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

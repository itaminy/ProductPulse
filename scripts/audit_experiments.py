"""Reproduce the report and independently compare estimates with generator inputs."""

import argparse
import json
import os
from datetime import date
from pathlib import Path
from time import perf_counter

from analytics import Analytics
from analytics.experiments import analyze


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--ground-truth", type=Path, help="Optional local generator file for comparison after analysis.")
    args = parser.parse_args()
    with Analytics(os.environ["DATABASE_URL"]).snapshot() as conn:
        start = perf_counter()
        results = analyze(conn, as_of=args.as_of)
        elapsed = perf_counter() - start
        counts = conn.execute("""
            SELECT count(*) AS attempts, count(*) FILTER (WHERE completed) AS completed,
                count(*) FILTER (WHERE NOT completed) AS incomplete FROM etl.signup_attempts
        """).fetchone()
    truth = {}
    if args.ground_truth:
        truth = json.loads(args.ground_truth.read_text(encoding="utf-8"))["experiment_probability_changes"]
    print(f"Analysis took {elapsed:.3f} s. Signup source: {counts}.")
    print("| Experiment | Control (events/n) | Treatment (events/n) | Effect, pp | Uplift | CI, pp | p-value | SRM p | Generator |")
    print("| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |")
    for experiment in results:
        for row in experiment["comparisons"]:
            baseline, variant = (f'{row[key+"_value"]:.2%} ({row[key+"_events"]}/{row[key+"_n"]})'
                                 if row[key+"_value"] is not None else "—" for key in ("control", "treatment"))
            delta = f'{row["effect"]*100:+.2f}' if row["effect"] is not None else "—"
            interval = f'{row["ci_low"]*100:+.2f} to {row["ci_high"]*100:+.2f}' if row["ci_low"] is not None else "—"
            p = f'{row["p_value"]:.4g}' if row["p_value"] is not None else "—"
            srm = f'{experiment["srm_p"]:.4f}' if experiment["srm_p"] is not None else "—"
            uplift = f'{row["uplift"]:+.2%}' if row["uplift"] is not None else "—"
            adjustment = truth.get(experiment["code"], {})
            if isinstance(adjustment, dict):
                adjustment = adjustment.get("effect")
            print(f'| {experiment["code"]} | {baseline} | {variant} | {delta} | {uplift} | {interval} | {p} | {srm} | {adjustment if adjustment is not None else "—"} |')


if __name__ == "__main__":
    main()

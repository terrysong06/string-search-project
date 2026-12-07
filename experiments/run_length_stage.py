"""Run one sequential DAY 7 text-length stage."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from experiments.benchmark import _expand_cases, run_benchmark


STAGE_LENGTHS = {
    "A": 1_000,
    "B": 10_000,
    "C": 100_000,
    "D": 1_000_000,
}


def run_stage(
    stage: str,
    config_path: str | Path = "configs/length_experiment.json",
    output_root: str | Path = "results",
) -> Path:
    if stage not in STAGE_LENGTHS:
        raise ValueError(f"stage must be one of {tuple(STAGE_LENGTHS)}")
    resolved_config = Path(config_path)
    config = json.loads(resolved_config.read_text(encoding="utf-8"))
    config["name"] = f"length_stage_{stage}"
    config["cases"]["text_lengths"] = [STAGE_LENGTHS[stage]]

    try:
        cases = _expand_cases(config)
    except RuntimeError as error:
        failure_root = Path(output_root) / f"length_stage_{stage}"
        failure_root.mkdir(parents=True, exist_ok=True)
        failure_path = failure_root / (
            "generation_failure_"
            f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_"
            f"{uuid.uuid4().hex[:8]}.json"
        )
        failure_path.write_text(
            json.dumps(
                {
                    "stage": stage,
                    "text_length": STAGE_LENGTHS[stage],
                    "status": "generation_failed_not_measured",
                    "error": str(error),
                    "configuration": config,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        raise

    if len(cases) != 24:
        raise AssertionError(f"stage {stage} expanded to {len(cases)} cases, expected 24")
    result_dir = run_benchmark(
        config,
        Path(output_root) / f"length_stage_{stage}",
        config_path=resolved_config,
    )
    print(f"stage={stage} input_cases={len(cases)} result_dir={result_dir}")
    return result_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=STAGE_LENGTHS, required=True)
    parser.add_argument(
        "--config", default="configs/length_experiment.json", type=Path
    )
    parser.add_argument("--output-root", default="results", type=Path)
    arguments = parser.parse_args()
    run_stage(arguments.stage, arguments.config, arguments.output_root)


if __name__ == "__main__":
    main()

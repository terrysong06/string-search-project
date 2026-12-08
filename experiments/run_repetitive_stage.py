"""Run one sequential DAY 8 repetitive-string benchmark stage."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from experiments.benchmark import _expand_cases, run_benchmark


STAGE_LENGTHS = {
    "A": 1_000,
    "B": 10_000,
    "C": 100_000,
    "D": 1_000_000,
}


def _read_configuration(path: str | Path) -> dict[str, object]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_stage(
    stage: str,
    config_path: str | Path = "configs/repetitive_experiment.json",
    output_root: str | Path = "results",
) -> Path:
    if stage not in STAGE_LENGTHS:
        raise ValueError(f"stage must be one of {tuple(STAGE_LENGTHS)}")
    resolved_config = Path(config_path)
    config = _read_configuration(resolved_config)
    config["name"] = f"repetitive_stage_{stage}"
    cases = config["cases"]
    if not isinstance(cases, dict):
        raise ValueError("cases must be an object")
    cases["text_lengths"] = [STAGE_LENGTHS[stage]]
    expanded_cases = _expand_cases(config)
    if len(expanded_cases) != 12:
        raise AssertionError(
            f"stage {stage} expanded to {len(expanded_cases)} cases, expected 12"
        )
    started = time.monotonic()
    result_dir = run_benchmark(
        config,
        Path(output_root) / f"repetitive_stage_{stage}",
        config_path=resolved_config,
    )
    elapsed = time.monotonic() - started
    print(
        f"stage={stage} input_cases={len(expanded_cases)} "
        f"elapsed_seconds={elapsed:.3f} result_dir={result_dir}"
    )
    return result_dir


def run_boyer_moore_rules(
    config_path: str | Path = "configs/repetitive_experiment.json",
    output_root: str | Path = "results",
) -> Path:
    resolved_config = Path(config_path)
    root_config = _read_configuration(resolved_config)
    config = root_config.get("bm_rule_experiment")
    if not isinstance(config, dict):
        raise ValueError("configuration is missing bm_rule_experiment")
    expanded_cases = _expand_cases(config)
    if len(expanded_cases) != 14:
        raise AssertionError(
            f"BM rule experiment expanded to {len(expanded_cases)} cases, expected 14"
        )
    result_dir = run_benchmark(
        config,
        Path(output_root) / "repetitive_bm_rules",
        config_path=resolved_config,
    )
    print(f"bm_rule_cases={len(expanded_cases)} result_dir={result_dir}")
    return result_dir


def _record_generation_failure(
    stage: str, config: dict[str, object], output_root: str | Path, error: Exception
) -> None:
    failure_root = Path(output_root) / f"repetitive_stage_{stage}"
    failure_root.mkdir(parents=True, exist_ok=True)
    failure_path = failure_root / (
        "generation_failure_"
        f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=(*STAGE_LENGTHS, "rules"), required=True)
    parser.add_argument(
        "--config", default="configs/repetitive_experiment.json", type=Path
    )
    parser.add_argument("--output-root", default="results", type=Path)
    arguments = parser.parse_args()
    if arguments.stage == "rules":
        run_boyer_moore_rules(arguments.config, arguments.output_root)
    else:
        try:
            run_stage(arguments.stage, arguments.config, arguments.output_root)
        except RuntimeError as error:
            config = _read_configuration(arguments.config)
            _record_generation_failure(
                arguments.stage, config, arguments.output_root, error
            )
            raise


if __name__ == "__main__":
    main()

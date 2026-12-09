"""Run the DAY 9 Gutenberg and simulated DNA benchmark."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from experiments.benchmark import run_benchmark
from experiments.real_world_datasets import build_dataset_cases, extract_gutenberg_body


def run_experiment(
    config_path: str | Path = "configs/real_world_experiment.json",
    output_root: str | Path = "results/real_world_datasets",
) -> Path:
    config_file = Path(config_path).resolve()
    config = json.loads(config_file.read_text(encoding="utf-8"))
    source = config["dataset_source"]
    repository_root = Path(__file__).resolve().parents[1]
    source_path = repository_root / source["raw_file"]
    source_bytes = source_path.read_bytes()
    raw_hash = hashlib.sha256(source_bytes).hexdigest()
    if raw_hash != source["raw_sha256"]:
        raise ValueError(f"Gutenberg source SHA-256 mismatch: {source_path}")
    processed_text = extract_gutenberg_body(source_bytes)
    processed_hash = hashlib.sha256(processed_text.encode("utf-8")).hexdigest()
    if processed_hash != source["processed_body_sha256"]:
        raise ValueError("processed Gutenberg body SHA-256 does not match config")

    cases = build_dataset_cases(processed_text)
    expected_cases = (
        len(config["cases"]["dataset_types"])
        * len(config["cases"]["text_lengths"])
        * len(config["cases"]["pattern_lengths"])
        * len(config["cases"]["pattern_present"])
    )
    if len(cases) != expected_cases:
        raise AssertionError(
            f"generated {len(cases)} cases, expected {expected_cases}"
        )
    result_dir = run_benchmark(
        config,
        output_root,
        config_path=config_file,
        cases_override=cases,
    )
    print(f"Results: {result_dir}")
    print(f"Input conditions: {len(cases)}")
    print(f"Raw timing rows: {len(cases) * len(config['algorithms']) * config['repetitions']}")
    print(f"Count rows: {len(cases) * len(config['algorithms'])}")
    return result_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/real_world_experiment.json")
    parser.add_argument("--output-root", default="results/real_world_datasets")
    arguments = parser.parse_args()
    run_experiment(arguments.config, arguments.output_root)


if __name__ == "__main__":
    main()

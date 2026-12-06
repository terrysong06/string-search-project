"""Summary statistics for raw benchmark measurements."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Iterable, Mapping


TIMING_FIELDS = ("preprocessing_ns", "search_ns", "end_to_end_ns")


def quartile(values: Iterable[float], probability: float) -> float | None:
    """Linear-interpolated (type 7) quantile; return None for an empty sample."""
    if not 0 <= probability <= 1:
        raise ValueError("probability must be between 0 and 1")
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def summarize_values(values: Iterable[int | float]) -> dict[str, float | int | None]:
    sample = [float(value) for value in values]
    if not sample:
        return {
            "sample_count": 0,
            "mean": None,
            "median": None,
            "sample_stddev": None,
            "minimum": None,
            "maximum": None,
            "q1": None,
            "q3": None,
            "iqr": None,
            "cv": None,
        }

    mean = statistics.fmean(sample)
    median = statistics.median(sample)
    q1 = quartile(sample, 0.25)
    q3 = quartile(sample, 0.75)
    stddev = statistics.stdev(sample) if len(sample) >= 2 else None
    return {
        "sample_count": len(sample),
        "mean": mean,
        "median": median,
        "sample_stddev": stddev,
        "minimum": min(sample),
        "maximum": max(sample),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1 if q1 is not None and q3 is not None else None,
        "cv": stddev / mean if stddev is not None and mean != 0 else None,
    }


def summarize_raw_rows(
    raw_rows: Iterable[Mapping[str, object]],
) -> list[dict[str, object]]:
    grouped: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for row in raw_rows:
        for field in TIMING_FIELDS:
            grouped[(str(row["case_id"]), str(row["algorithm"]), field)].append(
                int(row[field])
            )

    records: list[dict[str, object]] = []
    for (case_id, algorithm, timing_type), values in sorted(grouped.items()):
        record: dict[str, object] = {
            "case_id": case_id,
            "algorithm": algorithm,
            "timing_type": timing_type,
        }
        record.update(summarize_values(values))
        records.append(record)

    medians = {
        (str(record["case_id"]), str(record["timing_type"]), str(record["algorithm"])):
        record["median"]
        for record in records
    }
    for record in records:
        case_id = str(record["case_id"])
        timing_type = str(record["timing_type"])
        naive_median = medians.get((case_id, timing_type, "naive"))
        algorithm_median = record["median"]
        record["speedup_vs_naive"] = (
            float(naive_median) / float(algorithm_median)
            if naive_median is not None
            and algorithm_median is not None
            and float(algorithm_median) != 0
            else None
        )
    return records

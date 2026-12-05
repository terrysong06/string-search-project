from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal, Mapping, Sequence


RuleMode = Literal["bad_character_only", "good_suffix_only", "both"]
ExperimentMode = Literal["default", "controlled"]


@dataclass(frozen=True, slots=True)
class BoyerMoorePreprocessing:
    """Immutable Boyer-Moore tables associated with one pattern."""

    pattern: str
    bad_character: Mapping[str, int]
    good_suffix: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class BoyerMooreStats:
    """Comparison and movement counts from one instrumented search."""

    preprocessing_comparisons: int
    search_comparisons: int
    pattern_shifts: int
    total_shift_distance: int
    average_shift_distance: float


def _strong_good_suffix_shifts(
    pattern: str, comparison_counter: list[int] | None = None
) -> tuple[int, ...]:
    """Build the strong good-suffix table indexed by mismatch position + 1."""
    pattern_length = len(pattern)
    shifts = [0] * (pattern_length + 1)
    border_positions = [0] * (pattern_length + 1)

    suffix_index = pattern_length
    border_index = pattern_length + 1
    border_positions[suffix_index] = border_index

    while suffix_index > 0:
        while border_index <= pattern_length:
            if comparison_counter is not None:
                comparison_counter[0] += 1
            if pattern[suffix_index - 1] != pattern[border_index - 1]:
                if shifts[border_index] == 0:
                    shifts[border_index] = border_index - suffix_index
                border_index = border_positions[border_index]
            else:
                break

        suffix_index -= 1
        border_index -= 1
        border_positions[suffix_index] = border_index

    border_index = border_positions[0]
    for index in range(pattern_length + 1):
        if shifts[index] == 0:
            shifts[index] = border_index
        if index == border_index:
            border_index = border_positions[border_index]

    return tuple(shifts)


def _build_preprocessing(
    pattern: str, comparison_counter: list[int] | None = None
) -> BoyerMoorePreprocessing:
    bad_character = {character: index for index, character in enumerate(pattern)}
    good_suffix = _strong_good_suffix_shifts(pattern, comparison_counter)
    return BoyerMoorePreprocessing(
        pattern=pattern,
        bad_character=MappingProxyType(bad_character),
        good_suffix=good_suffix,
    )


def preprocess_boyer_moore(pattern: str) -> BoyerMoorePreprocessing:
    """Build immutable bad-character and strong good-suffix tables."""
    return _build_preprocessing(pattern)


def preprocess_boyer_moore_with_comparisons(
    pattern: str,
) -> tuple[BoyerMoorePreprocessing, int]:
    """Build preprocessing tables and count pattern comparisons in that work."""
    comparison_counter = [0]
    tables = _build_preprocessing(pattern, comparison_counter)
    return tables, comparison_counter[0]


def bad_character_shift(
    table: Mapping[str, int], mismatched_character: str, mismatch_index: int
) -> int:
    """Return the safe bad-character shift for one mismatch."""
    if mismatch_index < 0:
        raise ValueError("mismatch index must be non-negative")
    return max(1, mismatch_index - table.get(mismatched_character, -1))


def good_suffix_shift(table: Sequence[int], mismatch_index: int) -> int:
    """Return the strong good-suffix shift for one mismatch position."""
    if mismatch_index < 0 or mismatch_index + 1 >= len(table):
        raise ValueError("mismatch index is outside the good-suffix table")
    return table[mismatch_index + 1]


def _validate_mode(mode: str) -> RuleMode:
    if mode == "bad_character_only":
        return "bad_character_only"
    if mode == "good_suffix_only":
        return "good_suffix_only"
    if mode == "both":
        return "both"
    raise ValueError(
        "mode must be 'bad_character_only', 'good_suffix_only', or 'both'"
    )


def _validate_experiment_mode(experiment_mode: str) -> ExperimentMode:
    if experiment_mode == "default":
        return "default"
    if experiment_mode == "controlled":
        return "controlled"
    raise ValueError("experiment_mode must be 'default' or 'controlled'")


def _mismatch_shift(
    tables: BoyerMoorePreprocessing,
    mismatched_character: str,
    mismatch_index: int,
    mode: RuleMode,
) -> int:
    bad_shift = (
        bad_character_shift(
            tables.bad_character, mismatched_character, mismatch_index
        )
        if mode in ("bad_character_only", "both")
        else 1
    )
    suffix_shift = (
        good_suffix_shift(tables.good_suffix, mismatch_index)
        if mode in ("good_suffix_only", "both")
        else 1
    )
    return max(bad_shift, suffix_shift)


def _match_shift(
    tables: BoyerMoorePreprocessing,
    mode: RuleMode,
    experiment_mode: ExperimentMode,
) -> int:
    if experiment_mode == "controlled":
        return 1
    if mode == "bad_character_only":
        return 1
    return tables.good_suffix[0]


def _check_preprocessing(
    pattern: str, preprocessing: BoyerMoorePreprocessing
) -> None:
    if preprocessing.pattern != pattern:
        raise ValueError("preprocessing tables were built for a different pattern")


def boyer_moore_search_with_preprocessing(
    text: str,
    pattern: str,
    preprocessing: BoyerMoorePreprocessing,
    *,
    mode: RuleMode = "both",
    experiment_mode: ExperimentMode = "default",
) -> list[int]:
    """Search with reusable preprocessing tables and no instrumentation."""
    selected_mode = _validate_mode(mode)
    selected_experiment_mode = _validate_experiment_mode(experiment_mode)
    _check_preprocessing(pattern, preprocessing)
    pattern_length = len(pattern)
    if pattern_length == 0:
        return list(range(len(text) + 1))

    positions = []
    alignment = 0
    last_alignment = len(text) - pattern_length
    while alignment <= last_alignment:
        pattern_index = pattern_length - 1
        while (
            pattern_index >= 0
            and text[alignment + pattern_index] == pattern[pattern_index]
        ):
            pattern_index -= 1

        if pattern_index < 0:
            positions.append(alignment)
            alignment += _match_shift(
                preprocessing, selected_mode, selected_experiment_mode
            )
        else:
            alignment += _mismatch_shift(
                preprocessing,
                text[alignment + pattern_index],
                pattern_index,
                selected_mode,
            )

    return positions


def boyer_moore_search(
    text: str,
    pattern: str,
    *,
    mode: RuleMode = "both",
    experiment_mode: ExperimentMode = "default",
) -> list[int]:
    """Return every pattern start index without collecting search statistics."""
    preprocessing = preprocess_boyer_moore(pattern)
    return boyer_moore_search_with_preprocessing(
        text,
        pattern,
        preprocessing,
        mode=mode,
        experiment_mode=experiment_mode,
    )


def boyer_moore_search_with_stats(
    text: str,
    pattern: str,
    *,
    preprocessing: BoyerMoorePreprocessing | None = None,
    mode: RuleMode = "both",
    experiment_mode: ExperimentMode = "default",
) -> tuple[list[int], BoyerMooreStats]:
    """Run a separate instrumented search with comparison and shift statistics."""
    selected_mode = _validate_mode(mode)
    selected_experiment_mode = _validate_experiment_mode(experiment_mode)
    if preprocessing is None:
        preprocessing, preprocessing_comparisons = (
            preprocess_boyer_moore_with_comparisons(pattern)
        )
    else:
        _check_preprocessing(pattern, preprocessing)
        preprocessing_comparisons = 0

    pattern_length = len(pattern)
    if pattern_length == 0:
        return (
            list(range(len(text) + 1)),
            BoyerMooreStats(preprocessing_comparisons, 0, 0, 0, 0.0),
        )

    positions = []
    search_comparisons = 0
    pattern_shifts = 0
    total_shift_distance = 0
    alignment = 0
    last_alignment = len(text) - pattern_length
    while alignment <= last_alignment:
        pattern_index = pattern_length - 1
        while pattern_index >= 0:
            search_comparisons += 1
            if text[alignment + pattern_index] != pattern[pattern_index]:
                break
            pattern_index -= 1

        if pattern_index < 0:
            positions.append(alignment)
            shift_distance = _match_shift(
                preprocessing, selected_mode, selected_experiment_mode
            )
        else:
            shift_distance = _mismatch_shift(
                preprocessing,
                text[alignment + pattern_index],
                pattern_index,
                selected_mode,
            )

        pattern_shifts += 1
        total_shift_distance += shift_distance
        alignment += shift_distance

    average_shift_distance = (
        total_shift_distance / pattern_shifts if pattern_shifts else 0.0
    )
    return positions, BoyerMooreStats(
        preprocessing_comparisons=preprocessing_comparisons,
        search_comparisons=search_comparisons,
        pattern_shifts=pattern_shifts,
        total_shift_distance=total_shift_distance,
        average_shift_distance=average_shift_distance,
    )

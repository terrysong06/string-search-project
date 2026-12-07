"""Deterministic input generation and independent match verification."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
from itertools import product
import json
import random


ALPHABET_SIZES = (2, 4, 26, 128)
INPUT_TYPES = (
    "random",
    "random_absent_extra_symbol",
    "random_absent_same_alphabet",
    "repeated_full_match",
    "repeated_last_character_mismatch",
    "periodic",
)
ABSENCE_MODES = ("guaranteed", "observed")
_ABSENT_CHARACTER = "\U0010ffff"
_MAX_ENUMERATED_PATTERNS = 100_000
_MAX_ABSENCE_ATTEMPTS = 1_000


def independent_positions(text: str, pattern: str) -> list[int]:
    """Return all match positions using a simple, independent slicing oracle."""
    if not pattern:
        return list(range(len(text) + 1))
    return [
        start
        for start in range(len(text) - len(pattern) + 1)
        if text[start : start + len(pattern)] == pattern
    ]


def _alphabet(size: int) -> tuple[str, ...]:
    if size not in ALPHABET_SIZES:
        raise ValueError(f"alphabet_size must be one of {ALPHABET_SIZES}")
    return tuple(chr(0x100 + index) for index in range(size))


def _insertion_index(
    position: str | int,
    text_length: int,
    pattern_length: int,
    rng: random.Random,
) -> int:
    last_start = text_length - pattern_length
    if last_start < 0:
        raise ValueError("a present pattern cannot be longer than the text")
    if isinstance(position, int):
        if not 0 <= position <= last_start:
            raise ValueError("numeric insertion position is outside valid starts")
        return position
    positions = {
        "start": 0,
        "middle": last_start // 2,
        "end": last_start,
    }
    if position == "random":
        return rng.randrange(last_start + 1)
    if position not in positions:
        raise ValueError("insertion_position must be start, middle, end, or an index")
    return positions[position]


@dataclass(frozen=True)
class DatasetCase:
    case_id: str
    text: str
    pattern: str
    input_type: str
    generation_input_type: str
    text_length: int
    pattern_length: int
    alphabet_size: int
    seed: int
    generation_attempts: int
    requested_pattern_present: bool | None
    actual_pattern_present: bool
    match_count: int
    insertion_position: str | int
    actual_insertion_index: int | None
    selected_pattern_start: int | None
    absence_mode: str
    absence_guarantee: str
    character_set_changed: bool
    extra_character_used: bool
    text_sha256: str
    pattern_sha256: str

    def metadata(self) -> dict[str, object]:
        record = asdict(self)
        record.pop("text")
        record.pop("pattern")
        return record


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _same_alphabet_absent_pattern(
    text: str,
    pattern_length: int,
    alphabet: tuple[str, ...],
    rng: random.Random,
) -> tuple[str, int]:
    if pattern_length == 0:
        raise ValueError("an empty pattern cannot be absent")
    if pattern_length > len(text):
        return "".join(rng.choice(alphabet) for _ in range(pattern_length)), 1

    possible_pattern_count = len(alphabet) ** pattern_length
    if possible_pattern_count <= _MAX_ENUMERATED_PATTERNS:
        observed = {
            text[start : start + pattern_length]
            for start in range(len(text) - pattern_length + 1)
        }
        absent = [
            pattern
            for characters in product(alphabet, repeat=pattern_length)
            if (pattern := "".join(characters)) not in observed
        ]
        if not absent:
            raise ValueError(
                "this text contains every pattern over the selected alphabet "
                f"for m={pattern_length}; same-alphabet absence is impossible"
            )
        return rng.choice(absent), 1

    for attempt in range(1, _MAX_ABSENCE_ATTEMPTS + 1):
        pattern = "".join(rng.choice(alphabet) for _ in range(pattern_length))
        if not independent_positions(text, pattern):
            return pattern, attempt
    raise RuntimeError(
        "could not find a same-alphabet absent pattern after "
        f"{_MAX_ABSENCE_ATTEMPTS} attempts; use guaranteed absence or a longer pattern"
    )


def generate_case(
    *,
    text_length: int,
    pattern_length: int,
    alphabet_size: int,
    seed: int,
    pattern_present: bool | None,
    insertion_position: str | int = "random",
    input_type: str = "random",
    absence_mode: str = "guaranteed",
) -> DatasetCase:
    """Generate one deterministic case and record how presence/absence was made."""
    if text_length < 0 or pattern_length < 0:
        raise ValueError("text_length and pattern_length must be non-negative")
    if input_type not in INPUT_TYPES:
        raise ValueError(f"input_type must be one of {INPUT_TYPES}")
    if absence_mode not in ABSENCE_MODES:
        raise ValueError(f"absence_mode must be one of {ABSENCE_MODES}")
    if pattern_length == 0 and pattern_present is False:
        raise ValueError("an empty pattern always matches every text boundary")

    generation_input_type = input_type
    if input_type == "random_absent_extra_symbol":
        if pattern_present is not False or absence_mode != "guaranteed":
            raise ValueError(
                "random_absent_extra_symbol requires pattern_present=False "
                "and absence_mode='guaranteed'"
            )
        generation_input_type = "random"
    elif input_type == "random_absent_same_alphabet":
        if pattern_present is not False or absence_mode != "observed":
            raise ValueError(
                "random_absent_same_alphabet requires pattern_present=False "
                "and absence_mode='observed'"
            )
        generation_input_type = "random"

    alphabet = _alphabet(alphabet_size)
    rng = random.Random(seed)
    actual_insertion: int | None = None
    generation_attempts = 1
    changed_charset = False
    used_extra_character = False
    absence_guarantee = "not_requested"

    if generation_input_type == "repeated_full_match":
        if pattern_present is False:
            raise ValueError("repeated_full_match conflicts with pattern_present=False")
        if pattern_length > text_length:
            raise ValueError("repeated_full_match requires pattern_length <= text_length")
        text = "A" * text_length
        pattern = "A" * pattern_length
        absence_guarantee = "repeated_exact_pattern_construction"
        requested = True if pattern_present is None else pattern_present
    elif generation_input_type == "repeated_last_character_mismatch":
        if pattern_present is True:
            raise ValueError(
                "repeated_last_character_mismatch conflicts with pattern_present=True"
            )
        text = "A" * text_length
        pattern = "A" * max(pattern_length - 1, 0) + ("B" if pattern_length else "")
        requested = False if pattern_present is None else pattern_present
        absence_guarantee = "last_character_differs_from_repeated_text"
    elif generation_input_type == "periodic":
        cycle = alphabet[: min(3, len(alphabet))]
        text = "".join(cycle[index % len(cycle)] for index in range(text_length))
        pattern = "".join(cycle[index % len(cycle)] for index in range(pattern_length))
        requested = pattern_present
        absence_guarantee = "periodic_substring_or_requested_injection"
    else:
        text = "".join(rng.choice(alphabet) for _ in range(text_length))
        pattern = "".join(rng.choice(alphabet) for _ in range(pattern_length))
        requested = pattern_present

    if requested is True and not independent_positions(text, pattern):
        actual_insertion = _insertion_index(
            insertion_position, text_length, pattern_length, rng
        )
        text = text[:actual_insertion] + pattern + text[actual_insertion + pattern_length :]
        absence_guarantee = "pattern_inserted_at_recorded_position"
    elif requested is False and absence_mode == "guaranteed":
        if generation_input_type == "repeated_last_character_mismatch":
            absence_guarantee = "last_character_differs_from_repeated_text"
        elif pattern_length:
            if generation_input_type == "random":
                text = "".join(rng.choice(alphabet) for _ in range(text_length))
            pattern = (
                _ABSENT_CHARACTER
                + "".join(rng.choice(alphabet) for _ in range(pattern_length - 1))
            )
            changed_charset = True
            used_extra_character = True
            absence_guarantee = "pattern_uses_character_outside_text_alphabet"
            if generation_input_type == "random":
                input_type = "random_absent_extra_symbol"
        else:
            raise ValueError("an empty pattern cannot be absent")
    elif requested is False and absence_mode == "observed":
        if generation_input_type == "repeated_last_character_mismatch":
            absence_guarantee = "last_character_differs_from_repeated_text"
        elif generation_input_type == "random":
            pattern, generation_attempts = _same_alphabet_absent_pattern(
                text, pattern_length, alphabet, rng
            )
            input_type = "random_absent_same_alphabet"
            absence_guarantee = "observed_absence_without_alphabet_change"
        else:
            pattern, generation_attempts = _same_alphabet_absent_pattern(
                text, pattern_length, alphabet, rng
            )
            absence_guarantee = "observed_absence_without_alphabet_change"
    elif requested is None:
        absence_guarantee = "natural_random_or_periodic_outcome"

    matches = independent_positions(text, pattern)
    actual_presence = bool(matches)
    if requested is not None and actual_presence != requested:
        raise RuntimeError(
            "generated input does not satisfy requested pattern presence "
            f"(requested={requested}, actual={actual_presence})"
        )

    identifier_data = {
        "input_type": input_type,
        "generation_input_type": generation_input_type,
        "n": text_length,
        "m": pattern_length,
        "alphabet_size": alphabet_size,
        "seed": seed,
        "requested_pattern_present": requested,
        "text_sha256": _sha256(text),
        "pattern_sha256": _sha256(pattern),
    }
    case_id = "case-" + hashlib.sha256(
        json.dumps(identifier_data, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    return DatasetCase(
        case_id=case_id,
        text=text,
        pattern=pattern,
        input_type=input_type,
        generation_input_type=generation_input_type,
        text_length=text_length,
        pattern_length=pattern_length,
        alphabet_size=alphabet_size,
        seed=seed,
        generation_attempts=generation_attempts,
        requested_pattern_present=requested,
        actual_pattern_present=actual_presence,
        match_count=len(matches),
        insertion_position=insertion_position,
        actual_insertion_index=actual_insertion,
        selected_pattern_start=None,
        absence_mode=absence_mode,
        absence_guarantee=absence_guarantee,
        character_set_changed=changed_charset,
        extra_character_used=used_extra_character,
        text_sha256=_sha256(text),
        pattern_sha256=_sha256(pattern),
    )


def generate_length_case(
    *,
    text_length: int,
    pattern_length: int,
    alphabet_size: int,
    seed: int,
    pattern_present: bool,
) -> DatasetCase:
    """Generate a length-experiment case without changing the seeded text."""
    if text_length < 0 or pattern_length < 1:
        raise ValueError("text_length must be non-negative and pattern_length positive")
    if pattern_length > text_length:
        raise ValueError("length experiments require pattern_length <= text_length")

    alphabet = _alphabet(alphabet_size)
    rng = random.Random(seed)
    text = "".join(rng.choice(alphabet) for _ in range(text_length))
    selected_start: int | None = None
    attempts = 1

    if pattern_present:
        selected_start = rng.randrange(text_length - pattern_length + 1)
        pattern = text[selected_start : selected_start + pattern_length]
        input_type = "random"
        absence_mode = "not_applicable"
        absence_guarantee = "pattern_selected_from_unchanged_text"
    else:
        pattern = ""
        for attempts in range(1, _MAX_ABSENCE_ATTEMPTS + 1):
            candidate = "".join(rng.choice(alphabet) for _ in range(pattern_length))
            if not independent_positions(text, candidate):
                pattern = candidate
                break
        if not pattern:
            raise RuntimeError(
                "same-alphabet absent-pattern generation failed after "
                f"{_MAX_ABSENCE_ATTEMPTS} attempts "
                f"(n={text_length}, m={pattern_length}, seed={seed})"
            )
        input_type = "random_absent_same_alphabet"
        absence_mode = "observed"
        absence_guarantee = "conditional_same_alphabet_sampling_verified_absent"

    matches = independent_positions(text, pattern)
    if bool(matches) is not pattern_present:
        raise AssertionError("length-experiment input failed independent verification")

    text_hash = _sha256(text)
    pattern_hash = _sha256(pattern)
    identity = {
        "input_type": input_type,
        "n": text_length,
        "m": pattern_length,
        "alphabet_size": alphabet_size,
        "seed": seed,
        "pattern_present": pattern_present,
        "text_sha256": text_hash,
        "pattern_sha256": pattern_hash,
    }
    case_id = "case-" + hashlib.sha256(
        json.dumps(identity, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    return DatasetCase(
        case_id=case_id,
        text=text,
        pattern=pattern,
        input_type=input_type,
        generation_input_type="shared_text_random",
        text_length=text_length,
        pattern_length=pattern_length,
        alphabet_size=alphabet_size,
        seed=seed,
        generation_attempts=attempts,
        requested_pattern_present=pattern_present,
        actual_pattern_present=bool(matches),
        match_count=len(matches),
        insertion_position="selected_substring" if pattern_present else "none",
        actual_insertion_index=None,
        selected_pattern_start=selected_start,
        absence_mode=absence_mode,
        absence_guarantee=absence_guarantee,
        character_set_changed=False,
        extra_character_used=False,
        text_sha256=text_hash,
        pattern_sha256=pattern_hash,
    )

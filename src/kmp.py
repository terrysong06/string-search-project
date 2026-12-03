def compute_lps(pattern: str) -> list[int]:
    """Return the longest proper prefix/suffix length for each pattern prefix."""
    lps = [0] * len(pattern)
    prefix_length = 0
    index = 1

    while index < len(pattern):
        if pattern[index] == pattern[prefix_length]:
            prefix_length += 1
            lps[index] = prefix_length
            index += 1
        elif prefix_length:
            prefix_length = lps[prefix_length - 1]
        else:
            index += 1

    return lps


def compute_lps_with_comparisons(pattern: str) -> tuple[list[int], int]:
    """Return the LPS table and its pattern-character comparison count."""
    lps = [0] * len(pattern)
    prefix_length = 0
    index = 1
    comparisons = 0

    while index < len(pattern):
        comparisons += 1
        if pattern[index] == pattern[prefix_length]:
            prefix_length += 1
            lps[index] = prefix_length
            index += 1
        elif prefix_length:
            prefix_length = lps[prefix_length - 1]
        else:
            index += 1

    return lps, comparisons


def kmp_search_with_lps(text: str, pattern: str, lps: list[int]) -> list[int]:
    """Search using a precomputed LPS table and return every match position."""
    if not pattern:
        return list(range(len(text) + 1))

    positions = []
    text_index = 0
    pattern_index = 0

    while text_index < len(text):
        if text[text_index] == pattern[pattern_index]:
            text_index += 1
            pattern_index += 1
            if pattern_index == len(pattern):
                positions.append(text_index - pattern_index)
                pattern_index = lps[pattern_index - 1]
        elif pattern_index:
            pattern_index = lps[pattern_index - 1]
        else:
            text_index += 1

    return positions


def kmp_search_with_lps_and_comparisons(
    text: str, pattern: str, lps: list[int]
) -> tuple[list[int], int]:
    """Search using a precomputed LPS table and count text-pattern comparisons."""
    if not pattern:
        return list(range(len(text) + 1)), 0

    positions = []
    text_index = 0
    pattern_index = 0
    comparisons = 0

    while text_index < len(text):
        comparisons += 1
        if text[text_index] == pattern[pattern_index]:
            text_index += 1
            pattern_index += 1
            if pattern_index == len(pattern):
                positions.append(text_index - pattern_index)
                pattern_index = lps[pattern_index - 1]
        elif pattern_index:
            pattern_index = lps[pattern_index - 1]
        else:
            text_index += 1

    return positions, comparisons


def kmp_search(text: str, pattern: str) -> list[int]:
    """Return every starting index where pattern occurs in text."""
    return kmp_search_with_lps(text, pattern, compute_lps(pattern))


def kmp_search_with_comparisons(text: str, pattern: str) -> tuple[list[int], int, int]:
    """Return match positions, LPS comparisons, and search comparisons."""
    lps, preprocessing_comparisons = compute_lps_with_comparisons(pattern)
    positions, search_comparisons = kmp_search_with_lps_and_comparisons(
        text, pattern, lps
    )
    return positions, preprocessing_comparisons, search_comparisons

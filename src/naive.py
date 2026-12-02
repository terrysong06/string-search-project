def naive_search(text: str, pattern: str) -> list[int]:
    """Return every starting index where pattern occurs in text."""
    text_length = len(text)
    pattern_length = len(pattern)

    if pattern_length == 0:
        return list(range(text_length + 1))

    positions = []
    for start in range(text_length - pattern_length + 1):
        offset = 0
        while offset < pattern_length and text[start + offset] == pattern[offset]:
            offset += 1
        if offset == pattern_length:
            positions.append(start)
    return positions


def naive_search_with_comparisons(text: str, pattern: str) -> tuple[list[int], int]:
    """Return every match index and the number of character comparisons."""
    text_length = len(text)
    pattern_length = len(pattern)

    if pattern_length == 0:
        return list(range(text_length + 1)), 0

    positions = []
    comparisons = 0
    for start in range(text_length - pattern_length + 1):
        offset = 0
        while offset < pattern_length:
            comparisons += 1
            if text[start + offset] != pattern[offset]:
                break
            offset += 1
        if offset == pattern_length:
            positions.append(start)
    return positions, comparisons

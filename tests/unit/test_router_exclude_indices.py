from app.handler.router import _parse_exclude_indices


def test_parse_exclude_indices_empty_inputs():
    assert _parse_exclude_indices(None) == set()
    assert _parse_exclude_indices([]) == set()


def test_parse_exclude_indices_numeric_values():
    # Ints and numeric strings are both accepted; duplicates collapse.
    assert _parse_exclude_indices([1, "2", 2, "003"]) == {1, 2, 3}


def test_parse_exclude_indices_skips_invalid_values():
    assert _parse_exclude_indices(["abc", None, 5, "", [7]]) == {5}

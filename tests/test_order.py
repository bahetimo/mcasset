"""自然序排序键。"""

from __future__ import annotations

from mcasset import order


def test_natural_order_of_versions() -> None:
    versions = ["1.21.10", "1.21.7", "1.21.1", "1.21"]
    assert sorted(versions, key=order.natural_key) == ["1.21", "1.21.1", "1.21.7", "1.21.10"]


def test_numeric_chunk_precedes_text_chunk() -> None:
    assert order.natural_key("1a") < order.natural_key("a1")


def test_null_index_sorts_last() -> None:
    entries = [("1.0", None), ("1.0", "17"), ("1.0", "5")]
    ordered = sorted(entries, key=lambda item: order.version_order(item[1], item[0]))
    assert [index for _, index in ordered] == ["5", "17", None]


def test_versions_sort_naturally_within_index() -> None:
    entries = [("1.21.10", "26"), ("1.21.7", "26"), ("1.21.1", "26")]
    ordered = sorted(entries, key=lambda item: order.version_order(item[1], item[0]))
    assert [version for version, _ in ordered] == ["1.21.1", "1.21.7", "1.21.10"]


def test_natural_ties_fall_back_to_raw_string() -> None:
    assert order.version_order("05", "1.0") < order.version_order("5", "1.0")
    assert order.version_order("5", "1.05") < order.version_order("5", "1.5")

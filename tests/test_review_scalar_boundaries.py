"""DATA-06: normalize supported scalars, never silently coerce unsupported objects."""

from __future__ import annotations

from decimal import Decimal

import mudplot as mp
import numpy as np
import pytest
from mudplot.data import to_columns


@pytest.mark.parametrize(
    "value,expected",
    [
        (np.int8(-3), -3),
        (np.int64(-(2**63)), -(2**63)),
        (np.uint64(2**64 - 1), 2**64 - 1),
        (np.float16(1.25), 1.25),
        (np.float32(1.25), 1.25),
        (np.float64(1.25), 1.25),
        (np.bool_(True), True),
        (np.bool_(False), False),
        (np.str_("한글 Ω 😀"), "한글 Ω 😀"),
        (np.float16("nan"), None),
        (np.float32("nan"), None),
        (np.float64("nan"), None),
        (np.longdouble("nan"), None),
        (np.datetime64("NaT", "ns"), None),
        (np.timedelta64("NaT", "ns"), None),
    ],
)
@pytest.mark.parametrize("shape", ["mapping", "records", "object-array"])
def test_supported_numpy_scalars_cross_json_with_correct_builtin_values(
    value, expected, shape
):
    if shape == "mapping":
        source = {"value": [value]}
    elif shape == "records":
        source = [{"value": value}]
    else:
        source = {"value": np.array([value], dtype=object)}
    plot = mp.plot(source)
    restored = mp.Plot.from_json(plot.to_json()).spec.data.columns["value"][0]
    assert type(restored) is type(expected) and restored == expected


def test_numpy_masked_rows_preserve_zero_and_exclude_missing_from_recommendation(
    tmp_path,
):
    rows = [
        np.ma.array([10, 0]),
        np.ma.array([20, 99], mask=[False, True]),
        np.ma.array([30, 40]),
    ]
    expected = {"c0": [10, 20, 30], "c1": [0, None, 40]}
    assert to_columns(rows) == expected
    plot = mp.plot(rows).line("c0", "c1")
    assert plot.spec.data.columns == expected
    path = tmp_path / "masked-rows.mplot.json"
    mp.save_spec(plot.spec, path)
    saved = mp.load_spec(path)
    assert saved.data.columns == expected
    assert type(saved.data.columns["c1"][0]) is int

    profile = mp.recommend(rows, y="c1")["profiles"]["c1"]
    assert (profile["missing"], profile["zeros"], profile["median"]) == (1, 1, 20)


def test_numpy_masked_datetime_matrix_saves_nulls_and_exact_nanoseconds(tmp_path):
    timestamp = "2026-01-01T00:00:00.123456789"
    source = np.ma.array(
        [[timestamp], ["2026-01-02T00:00:00.987654321"], ["NaT"]],
        dtype="datetime64[ns]",
        mask=[[False], [True], [False]],
    )
    expected = {"c0": [timestamp, None, None]}
    assert to_columns(source) == expected
    plot = mp.plot(source)
    assert plot.spec.data.columns == expected
    path = tmp_path / "masked-datetimes.mplot.json"
    mp.save_spec(plot.spec, path)
    assert mp.load_spec(path).data.columns == expected


def test_numpy_zero_dimensional_cells_respect_mask():
    source = {"value": [np.ma.array(29, mask=True), np.ma.array(7, mask=False)]}
    expected = {"value": [None, 7]}
    assert to_columns(source) == expected
    assert mp.Plot.from_json(mp.plot(source).to_json()).spec.data.columns == expected


def test_numpy_zero_dimensional_datetime_cells_keep_exact_nanoseconds(tmp_path):
    text = "2026-01-01T00:00:00.123456789"
    stamp = np.datetime64(text, "ns")
    missing = np.datetime64("NaT", "ns")
    cells = [
        stamp,
        np.ma.array(stamp, mask=False),
        np.array(stamp),
        np.ma.array(stamp, mask=True),
        np.ma.array(missing, mask=False),
        np.array(missing),
        np.ma.array(np.datetime64(0, "ns"), mask=False),
    ]
    expected = {
        "at": [text, text, text, None, None, None, "1970-01-01T00:00:00.000000000"]
    }
    records = [{"at": cell} for cell in cells]
    assert to_columns({"at": cells}) == expected
    assert to_columns(records) == expected
    for number, source in enumerate(({"at": cells}, records)):
        plot = mp.plot(source)
        assert plot.spec.data.columns == expected
        path = tmp_path / f"datetime-cells-{number}.mplot.json"
        mp.save_spec(plot.spec, path)
        assert mp.load_spec(path).data.columns == expected

    zeros = to_columns({"value": [np.ma.array(0, mask=False), np.array(0)]})
    assert zeros == {"value": [0, 0]}
    assert [type(value) for value in zeros["value"]] == [int, int]


@pytest.mark.parametrize(
    "value",
    [
        Decimal("1.1234567890123456789"),
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        np.longdouble("1.1234567890123456789"),
        complex(1, 2),
        np.complex128(complex(float("nan"), 0)),
    ],
)
@pytest.mark.parametrize("shape", ["mapping", "records", "object-array"])
def test_unsupported_scalars_remain_objects_until_explicit_json_rejection(value, shape):
    source = (
        {"value": [value]}
        if shape == "mapping"
        else [{"value": value}]
        if shape == "records"
        else {"value": np.array([value], dtype=object)}
    )
    columns = to_columns(source)
    assert columns["value"][0] is value
    spec = mp.FigureSpec()
    spec.data.columns = columns
    with pytest.raises(ValueError) as caught:
        mp.to_json(spec)
    assert type(value).__name__ in str(caught.value)


def test_nonreflexive_custom_object_is_not_treated_as_missing_or_stringified():
    class Value:
        def __ne__(self, other):
            raise AssertionError("unknown objects are not missing-value sentinels")

        def __str__(self):
            raise AssertionError("unknown objects must not be stringified")

    value = Value()
    columns = to_columns({"value": [value]})
    assert columns["value"][0] is value
    spec = mp.FigureSpec()
    spec.data.columns = columns
    with pytest.raises(ValueError, match="Value is not a JSON value"):
        mp.to_json(spec)


def test_fresh_same_type_item_result_does_not_recurse_forever():
    calls = []

    class Value:
        def item(self):
            calls.append("item")
            return Value()

    value = Value()
    assert to_columns({"value": [value]})["value"][0] is value
    assert calls == ["item"]


def test_item_conversion_cycle_is_not_followed_through_unsupported_classes():
    calls = []

    class First:
        def item(self):
            calls.append("first")
            return Second()

    class Second:
        def item(self):
            calls.append("second")
            return First()

    value = First()
    assert to_columns({"value": [value]})["value"][0] is value
    assert calls == ["first"]


def test_item_protocol_returning_a_plain_supported_value_stays_supported():
    class Value:
        mask = True

        def item(self):
            return 2**80 + 1

    assert to_columns({"value": [Value()]}) == {"value": [2**80 + 1]}


def test_pandas_known_missing_scalars_remain_null():
    pd = pytest.importorskip("pandas")
    plot = mp.plot({"value": pd.Series([pd.NA, pd.NaT], dtype=object)})
    assert plot.spec.data.columns == {"value": [None, None]}
    assert mp.Plot.from_json(plot.to_json()).spec == plot.spec

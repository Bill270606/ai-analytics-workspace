"""Phase 4 checks for loader, profiler, schema mapping and cleaning (no database)."""

import pandas as pd
import pytest

from core.data import cleaning, loader, profiler, schema


def csv_bytes(text: str) -> bytes:
    return text.strip().encode("utf-8")


# ---------- loader ----------

def test_rejects_wrong_extension_and_empty_file():
    with pytest.raises(loader.DatasetValidationError):
        loader.validate_upload("report.pdf", 100)
    with pytest.raises(loader.DatasetValidationError):
        loader.validate_upload("sales.csv", 0)


def test_reads_semicolon_csv_and_strips_headers():
    df = loader.read_table(csv_bytes(" Date ;Sales\n2025-01-01;10\n"), ".csv")
    assert list(df.columns) == ["Date", "Sales"]


def test_rejects_duplicate_or_blank_headers():
    with pytest.raises(loader.DatasetValidationError):
        loader.read_table(csv_bytes("a,a\n1,2\n"), ".csv")
    with pytest.raises(loader.DatasetValidationError):
        loader.read_table(csv_bytes("a,\n1,2\n"), ".csv")


# ---------- profiler ----------

@pytest.fixture
def messy() -> pd.DataFrame:
    return pd.DataFrame({
        "Date": ["2025-01-01", "2025-01-02", "oops", "2025-01-02", "2025-01-03", "2025-01-04", "2025-01-05"],
        "Sales": ["100", "200", "#VALUE!", "200", None, "300", "400"],
        "Region": ["North", " South ", "North", " South ", "South", "North", "South"],
    })


def test_profile_finds_types_missing_invalid_duplicates(messy):
    report = profiler.profile_dataframe(messy)
    cols = {c["name"]: c for c in report["column_profiles"]}
    assert cols["Date"]["inferred_type"] == "datetime" and cols["Date"]["invalid_examples"] == ["oops"]
    assert cols["Sales"]["inferred_type"] == "numeric" and cols["Sales"]["invalid"] == 1
    assert cols["Sales"]["missing"] == 1
    assert cols["Region"]["has_extra_spaces"]
    assert report["duplicate_rows"] == 1


def test_profile_does_not_modify_input(messy):
    before = messy.copy()
    profiler.profile_dataframe(messy)
    pd.testing.assert_frame_equal(messy, before)


# ---------- schema ----------

def test_suggest_mapping_handles_vietnamese_names():
    mapping = schema.suggest_mapping(["Ngày đặt hàng", "Doanh thu", "Khách hàng", "Số lượng"])
    assert mapping == {"order_date": "Ngày đặt hàng", "revenue": "Doanh thu",
                       "customer_id": "Khách hàng", "quantity": "Số lượng"}


def test_validate_mapping_requires_date_and_revenue():
    errors = schema.validate_mapping({"revenue": "Sales"}, ["Sales"])
    assert any("Order date" in e for e in errors)


def test_apply_mapping_converts_types_and_derives_profit():
    raw = pd.DataFrame({"D": ["2025-01-01"], "S": ["1,000"], "C": ["400"]})
    out = schema.apply_mapping(raw, {"order_date": "D", "revenue": "S", "cost": "C"})
    assert out.loc[0, "revenue"] == 1000 and out.loc[0, "profit"] == 600
    assert pd.api.types.is_datetime64_any_dtype(out["order_date"])


def test_business_rules_flag_negative_revenue():
    std = pd.DataFrame({"revenue": [10, -5], "order_date": pd.to_datetime(["2025-01-01", "2025-01-02"])})
    assert schema.business_rule_issues(std)[0]["rule"] == "negative"


# ---------- cleaning ----------

def test_proposals_cover_each_problem(messy):
    ops = cleaning.propose_operations(messy, profiler.profile_dataframe(messy))
    kinds = {(o.op_type, o.params.get("column")) for o in ops}
    assert ("drop_duplicates", None) in kinds
    assert ("trim_whitespace", "Region") in kinds
    assert ("convert_numeric", "Sales") in kinds
    assert ("convert_datetime", "Date") in kinds


def test_apply_operations_returns_new_frame_and_keeps_input(messy):
    before = messy.copy()
    ops = [cleaning.CleaningOperation("trim_whitespace", {"column": "Region"}),
           cleaning.CleaningOperation("drop_duplicates"),
           cleaning.CleaningOperation("convert_numeric", {"column": "Sales"}),
           cleaning.CleaningOperation("drop_missing_rows", {"column": "Sales"})]
    result = cleaning.apply_operations(messy, ops)
    pd.testing.assert_frame_equal(messy, before)       # original untouched
    assert result["Sales"].tolist() == [100, 200, 300, 400]  # duplicate, invalid and empty rows gone
    assert set(result["Region"]) == {"North", "South"}


def test_unknown_operation_is_rejected_not_executed():
    with pytest.raises(ValueError):
        cleaning.apply_operation(pd.DataFrame({"a": [1]}), cleaning.CleaningOperation("os.system", {}))

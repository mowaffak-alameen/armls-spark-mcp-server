from datetime import date

from armls_mcp.filters import bt, clean_params, combine_and, eq, ge, le, spark_string


def test_spark_string_escapes_quotes_and_backslashes() -> None:
    assert spark_string("O'Connor \\ Main") == "'O\\'Connor \\\\ Main'"


def test_filter_builders() -> None:
    clauses = [eq("City", "Maricopa"), ge("ListPrice", 300000), le("CloseDate", date(2025, 1, 31))]
    assert (
        combine_and(clauses)
        == "City Eq 'Maricopa' And ListPrice Ge 300000 And CloseDate Le 2025-01-31"
    )
    assert bt("ListPrice", 300000, 600000) == "ListPrice Bt 300000,600000"


def test_clean_params_removes_empty_values() -> None:
    assert clean_params({"a": 1, "b": None, "c": "", "d": "ok"}) == {"a": 1, "d": "ok"}

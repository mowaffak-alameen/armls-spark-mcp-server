from __future__ import annotations

from datetime import date
from typing import Any


def spark_string(value: str) -> str:
    """Return a SparkQL-safe quoted string value."""
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def spark_date(value: date | str) -> str:
    return value.isoformat() if isinstance(value, date) else value


def eq(field: str, value: str | int | float | bool) -> str:
    if isinstance(value, bool):
        condition = "true" if value else "false"
    elif isinstance(value, (int, float)):
        condition = str(value)
    else:
        condition = spark_string(value)
    return f"{field} Eq {condition}"


def ge(field: str, value: int | float | date | str) -> str:
    condition = spark_date(value) if isinstance(value, date) else str(value)
    return f"{field} Ge {condition}"


def le(field: str, value: int | float | date | str) -> str:
    condition = spark_date(value) if isinstance(value, date) else str(value)
    return f"{field} Le {condition}"


def bt(field: str, start: int | float | date | str, end: int | float | date | str) -> str:
    start_value = spark_date(start) if isinstance(start, date) else str(start)
    end_value = spark_date(end) if isinstance(end, date) else str(end)
    return f"{field} Bt {start_value},{end_value}"


def combine_and(clauses: list[str]) -> str:
    return " And ".join(clause for clause in clauses if clause)


def clamp_limit(limit: int | None, *, default: int = 10, maximum: int = 25) -> int:
    if limit is None:
        return default
    return max(1, min(int(limit), maximum))


def clean_params(params: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in params.items() if value is not None and value != ""}

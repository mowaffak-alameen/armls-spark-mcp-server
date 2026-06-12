from __future__ import annotations

from typing import Any

DEFAULT_LISTING_FIELDS = [
    "ListingId",
    "ListingKey",
    "MlsStatus",
    "PropertyType",
    "PropertySubType",
    "ListPrice",
    "ClosePrice",
    "City",
    "StateOrProvince",
    "PostalCode",
    "StreetNumber",
    "StreetName",
    "StreetSuffix",
    "BedsTotal",
    "BathsTotal",
    "BuildingAreaTotal",
    "LotSizeArea",
    "YearBuilt",
    "DaysOnMarket",
    "CumulativeDaysOnMarket",
    "CloseDate",
    "ListDate",
    "Latitude",
    "Longitude",
]


def compact_listing_result(
    payload: dict[str, Any], *, fields: list[str] | None = None
) -> dict[str, Any]:
    """Reduce Spark listing response to Claude-friendly fields.

    Large MLS payloads can be token-heavy. This keeps the useful standard fields while
    retaining pagination metadata and raw Id/ResourceUri.
    """
    wanted = fields or DEFAULT_LISTING_FIELDS
    data = payload.get("D", payload)
    results = data.get("Results") or []
    compact_results: list[dict[str, Any]] = []

    for item in results:
        standard_fields = item.get("StandardFields") or {}
        compact_results.append(
            {
                "Id": item.get("Id"),
                "ResourceUri": item.get("ResourceUri"),
                "StandardFields": {
                    key: standard_fields.get(key) for key in wanted if key in standard_fields
                },
            }
        )

    return {
        "Success": data.get("Success", True),
        "Pagination": data.get("Pagination"),
        "Count": len(compact_results),
        "Results": compact_results,
    }


def compact_market_stats(payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Merge multiple market statistics endpoint responses by endpoint name."""
    return {name: response.get("D", response) for name, response in payloads.items()}

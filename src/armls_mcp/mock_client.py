from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

MOCK_MESSAGE = "Synthetic mock data for MCP demonstration only. Not live ARMLS data."

MOCK_LISTINGS: list[dict[str, Any]] = [
    {
        "Id": "mock-active-001",
        "ResourceUri": "/v1/listings/mock-active-001",
        "StandardFields": {
            "ListingId": "MOCK-ACTIVE-001",
            "ListingKey": "mock-active-key-001",
            "MlsStatus": "Active",
            "PropertyType": "A",
            "PropertySubType": "Single Family Residence",
            "ListPrice": 475000,
            "City": "Phoenix",
            "StateOrProvince": "AZ",
            "PostalCode": "85001",
            "StreetNumber": "101",
            "StreetName": "Demo",
            "StreetSuffix": "Ave",
            "BedsTotal": 3,
            "BathsTotal": 2,
            "BuildingAreaTotal": 1810,
            "LotSizeArea": 6200,
            "YearBuilt": 2016,
            "DaysOnMarket": 12,
            "CumulativeDaysOnMarket": 12,
            "ListDate": "2026-05-30",
            "Latitude": 33.4484,
            "Longitude": -112.0740,
            "OpenHouses": [
                {
                    "Date": "2026-06-20",
                    "StartTime": "11:00",
                    "EndTime": "14:00",
                    "Remarks": "Mock open house window.",
                }
            ],
        },
    },
    {
        "Id": "mock-active-002",
        "ResourceUri": "/v1/listings/mock-active-002",
        "StandardFields": {
            "ListingId": "MOCK-ACTIVE-002",
            "ListingKey": "mock-active-key-002",
            "MlsStatus": "Active",
            "PropertyType": "A",
            "PropertySubType": "Townhouse",
            "ListPrice": 540000,
            "City": "Scottsdale",
            "StateOrProvince": "AZ",
            "PostalCode": "85251",
            "StreetNumber": "202",
            "StreetName": "Sample",
            "StreetSuffix": "Way",
            "BedsTotal": 2,
            "BathsTotal": 2.5,
            "BuildingAreaTotal": 1560,
            "LotSizeArea": 2800,
            "YearBuilt": 2019,
            "DaysOnMarket": 7,
            "CumulativeDaysOnMarket": 7,
            "ListDate": "2026-06-03",
            "Latitude": 33.4942,
            "Longitude": -111.9261,
        },
    },
    {
        "Id": "mock-closed-001",
        "ResourceUri": "/v1/listings/mock-closed-001",
        "StandardFields": {
            "ListingId": "MOCK-CLOSED-001",
            "ListingKey": "mock-closed-key-001",
            "MlsStatus": "Closed",
            "PropertyType": "A",
            "PropertySubType": "Single Family Residence",
            "ListPrice": 459000,
            "ClosePrice": 452500,
            "City": "Phoenix",
            "StateOrProvince": "AZ",
            "PostalCode": "85001",
            "StreetNumber": "303",
            "StreetName": "Example",
            "StreetSuffix": "Dr",
            "BedsTotal": 3,
            "BathsTotal": 2,
            "BuildingAreaTotal": 1765,
            "LotSizeArea": 5900,
            "YearBuilt": 2015,
            "DaysOnMarket": 18,
            "CumulativeDaysOnMarket": 18,
            "CloseDate": "2026-04-24",
            "ListDate": "2026-03-30",
            "Latitude": 33.4491,
            "Longitude": -112.0703,
        },
    },
    {
        "Id": "mock-closed-002",
        "ResourceUri": "/v1/listings/mock-closed-002",
        "StandardFields": {
            "ListingId": "MOCK-CLOSED-002",
            "ListingKey": "mock-closed-key-002",
            "MlsStatus": "Closed",
            "PropertyType": "A",
            "PropertySubType": "Single Family Residence",
            "ListPrice": 489000,
            "ClosePrice": 482000,
            "City": "Phoenix",
            "StateOrProvince": "AZ",
            "PostalCode": "85001",
            "StreetNumber": "404",
            "StreetName": "Reference",
            "StreetSuffix": "Ln",
            "BedsTotal": 4,
            "BathsTotal": 2,
            "BuildingAreaTotal": 1930,
            "LotSizeArea": 6700,
            "YearBuilt": 2017,
            "DaysOnMarket": 21,
            "CumulativeDaysOnMarket": 21,
            "CloseDate": "2026-05-16",
            "ListDate": "2026-04-18",
            "Latitude": 33.4512,
            "Longitude": -112.0781,
        },
    },
]


class MockSparkClient:
    """Spark-shaped client used for demos and tests without ARMLS credentials."""

    async def aclose(self) -> None:
        return None

    async def get(self, path: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        params = dict(params or {})
        normalized_path = path.strip("/")
        if normalized_path == "listings":
            return self._listing_payload(params)
        if normalized_path == "listings/nearby":
            return self._listing_payload(params, nearby=True)
        if normalized_path.startswith("marketstatistics/"):
            return self._market_statistics_payload(
                normalized_path.rsplit("/", maxsplit=1)[-1], params
            )

        return {
            "D": {
                "Success": False,
                "MockData": True,
                "Message": f"MockSparkClient does not implement path '{normalized_path}'.",
                "Results": [],
            }
        }

    def _listing_payload(self, params: dict[str, Any], *, nearby: bool = False) -> dict[str, Any]:
        filter_expr = str(params.get("_filter", ""))
        if "UnparsedAddress" in filter_expr:
            listings = [MOCK_LISTINGS[0]]
        elif nearby:
            listings = [
                item
                for item in MOCK_LISTINGS
                if item["StandardFields"].get("MlsStatus") == "Closed"
            ]
        else:
            listings = list(MOCK_LISTINGS)

        listings = [listing for listing in listings if self._matches_filter(listing, filter_expr)]
        limit = self._limit(params)
        limited = deepcopy(listings[:limit])
        return {
            "D": {
                "Success": True,
                "MockData": True,
                "Message": MOCK_MESSAGE,
                "Pagination": {
                    "TotalRows": len(listings),
                    "PageSize": limit,
                    "CurrentPage": 1,
                    "TotalPages": 1,
                },
                "Results": limited,
            }
        }

    def _market_statistics_payload(self, kind: str, params: dict[str, Any]) -> dict[str, Any]:
        area_value = str(params.get("LocationValue") or "Mock Area")
        location_field = str(params.get("LocationField") or "City")
        options = str(params.get("Options") or "")
        return {
            "D": {
                "Success": True,
                "MockData": True,
                "Message": MOCK_MESSAGE,
                "Request": {
                    "LocationField": location_field,
                    "LocationValue": area_value,
                    "Options": options,
                    "PropertyTypeCode": params.get("PropertyTypeCode"),
                },
                "Results": [
                    {
                        "Area": area_value,
                        "Statistic": kind,
                        "Period": "2026-05",
                        "Metrics": _mock_metrics(kind),
                    }
                ],
            }
        }

    @staticmethod
    def _matches_filter(listing: dict[str, Any], filter_expr: str) -> bool:
        fields = listing["StandardFields"]
        for field in ("MlsStatus", "City", "PostalCode", "PropertyType", "ListingId"):
            expected = _extract_eq(filter_expr, field)
            if expected is not None and str(fields.get(field)) != expected:
                return False

        if not _matches_min_max(fields.get("ListPrice"), filter_expr, "ListPrice", numeric=True):
            return False
        return _matches_min_max(fields.get("CloseDate"), filter_expr, "CloseDate")

    @staticmethod
    def _limit(params: dict[str, Any]) -> int:
        try:
            return max(1, min(int(params.get("_limit", 10)), 25))
        except (TypeError, ValueError):
            return 10


def _extract_eq(filter_expr: str, field: str) -> str | None:
    marker = f"{field} Eq "
    start = filter_expr.find(marker)
    if start < 0:
        return None
    remainder = filter_expr[start + len(marker) :]
    if not remainder.startswith("'"):
        return remainder.split(" And ", maxsplit=1)[0].strip()
    value = []
    escaped = False
    for char in remainder[1:]:
        if escaped:
            value.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "'":
            break
        else:
            value.append(char)
    return "".join(value)


def _extract_comparison(filter_expr: str, field: str, operator: str) -> str | None:
    marker = f"{field} {operator} "
    start = filter_expr.find(marker)
    if start < 0:
        return None
    remainder = filter_expr[start + len(marker) :]
    return remainder.split(" And ", maxsplit=1)[0].strip()


def _mock_metrics(kind: str) -> dict[str, int | float]:
    if kind == "price":
        return {"ActiveMedianListPrice": 507500, "SoldMedianSoldPrice": 467250}
    if kind == "dom":
        return {"AverageDom": 19, "AverageCdom": 24}
    if kind == "ratio":
        return {"SaleToListPriceRatio": 0.985}
    if kind == "inventory":
        return {"ActiveListings": 42, "SoldListings": 18}
    return {}


def _matches_min_max(
    actual: Any,
    filter_expr: str,
    field: str,
    *,
    numeric: bool = False,
) -> bool:
    if actual is None:
        return True

    min_value = _extract_comparison(filter_expr, field, "Ge")
    max_value = _extract_comparison(filter_expr, field, "Le")
    if numeric:
        actual_number = float(actual)
        if min_value is not None and actual_number < float(min_value):
            return False
        return not (max_value is not None and actual_number > float(max_value))

    actual_value = str(actual)
    if min_value is not None and actual_value < min_value:
        return False
    return not (max_value is not None and actual_value > max_value)

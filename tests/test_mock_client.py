import asyncio

from armls_mcp.mock_client import MockSparkClient
from armls_mcp.normalize import compact_listing_result


def test_mock_listing_search_returns_spark_shaped_payload() -> None:
    client = MockSparkClient()
    payload = asyncio.run(
        client.get(
            "listings",
            params={
                "_filter": "MlsStatus Eq 'Active' And City Eq 'Phoenix' And ListPrice Ge 400000",
                "_limit": 5,
            },
        )
    )

    assert payload["D"]["Success"] is True
    assert payload["D"]["MockData"] is True
    assert payload["D"]["Results"][0]["StandardFields"]["ListingId"] == "MOCK-ACTIVE-001"

    compact = compact_listing_result(payload)
    assert compact["Count"] == 1
    assert compact["Results"][0]["StandardFields"]["City"] == "Phoenix"


def test_mock_nearby_returns_closed_comps() -> None:
    client = MockSparkClient()
    payload = asyncio.run(
        client.get(
            "listings/nearby",
            params={"_filter": "MlsStatus Eq 'Closed' And CloseDate Ge 2026-01-01", "_limit": 10},
        )
    )

    statuses = {result["StandardFields"]["MlsStatus"] for result in payload["D"]["Results"]}
    assert statuses == {"Closed"}


def test_mock_market_statistics_echoes_requested_area() -> None:
    client = MockSparkClient()
    payload = asyncio.run(
        client.get(
            "marketstatistics/inventory",
            params={
                "LocationField": "PostalCode",
                "LocationValue": "85001",
                "Options": "ActiveListings,SoldListings",
            },
        )
    )

    data = payload["D"]
    assert data["MockData"] is True
    assert data["Request"]["LocationValue"] == "85001"
    assert data["Results"][0]["Metrics"] == {"ActiveListings": 42, "SoldListings": 18}

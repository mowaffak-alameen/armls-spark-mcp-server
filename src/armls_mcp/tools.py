from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal, cast

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from .filters import clamp_limit, clean_params, combine_and, eq, ge, le, spark_string
from .normalize import compact_listing_result, compact_market_stats
from .spark_client import SparkApiError, SparkBackend

AreaType = Literal["city", "zip"]


def register_tools(mcp: FastMCP, spark: SparkBackend) -> None:
    """Register Claude-callable MCP tools."""

    @mcp.tool()
    async def search_active_listings(
        city: str | None = Field(None, description="City name, e.g. Maricopa or Phoenix."),
        zip_code: str | None = Field(None, description="Postal/ZIP code, e.g. 85138."),
        min_price: int | None = Field(None, ge=0, description="Minimum list price."),
        max_price: int | None = Field(None, ge=0, description="Maximum list price."),
        property_type: str | None = Field(
            None,
            description="Spark/FlexMLS property type code. Confirm ARMLS codes via metadata.",
        ),
        status: str = Field("Active", description="Listing status. Default: Active."),
        limit: int = Field(10, ge=1, le=25, description="Max results; Spark default max is 25."),
    ) -> dict[str, Any]:
        """Search active ARMLS listings by city, ZIP, price range, type, and status."""
        clauses: list[str] = []
        if status:
            clauses.append(eq("MlsStatus", status))
        if city:
            clauses.append(eq("City", city))
        if zip_code:
            clauses.append(eq("PostalCode", zip_code))
        if min_price is not None:
            clauses.append(ge("ListPrice", min_price))
        if max_price is not None:
            clauses.append(le("ListPrice", max_price))
        if property_type:
            clauses.append(eq("PropertyType", property_type))

        params = clean_params(
            {
                "_filter": combine_and(clauses),
                "_limit": clamp_limit(limit),
                "_pagination": 1,
                "_orderby": "-ListPrice",
            }
        )
        payload = await spark.get("listings", params=params)
        return compact_listing_result(payload)

    @mcp.tool()
    async def lookup_listing_by_mls_number(
        mls_number: str = Field(..., description="MLS listing number / ListingId."),
    ) -> dict[str, Any]:
        """Look up a listing by MLS number.

        Spark's individual listing endpoint uses ListingKey/Id, not the MLS number, so this
        tool searches ListingId and returns the matching record.
        """
        payload = await spark.get(
            "listings",
            params={"_filter": eq("ListingId", mls_number), "_limit": 1, "_pagination": 1},
        )
        return compact_listing_result(payload)

    @mcp.tool()
    async def pull_comparable_sales(
        address: str = Field(..., description="Subject property address, used for traceability."),
        start_date: str = Field(..., description="Closed sale start date, YYYY-MM-DD."),
        end_date: str = Field(..., description="Closed sale end date, YYYY-MM-DD."),
        radius_miles: float = Field(0.5, gt=0, le=10, description="Search radius around subject."),
        latitude: float | None = Field(
            None,
            description="Subject latitude. Pass with longitude to skip address lookup.",
        ),
        longitude: float | None = Field(
            None,
            description="Subject longitude. Pass with latitude to skip address lookup.",
        ),
        property_type: str | None = Field(None, description="Optional property type code."),
        limit: int = Field(10, ge=1, le=25, description="Max comparable sale records."),
    ) -> dict[str, Any]:
        """Pull comparable closed sales near an address within a radius and date range."""
        subject = {"address": address, "latitude": latitude, "longitude": longitude}
        if latitude is None or longitude is None:
            resolved = await _resolve_address_coordinates(spark, address)
            if resolved:
                latitude = resolved["latitude"]
                longitude = resolved["longitude"]
                subject.update(resolved)
            else:
                return {
                    "Success": False,
                    "Message": (
                        "Could not resolve address to MLS coordinates. "
                        "Pass latitude/longitude or verify ARMLS address fields."
                    ),
                    "Subject": subject,
                }

        clauses = [
            eq("MlsStatus", "Closed"),
            ge("CloseDate", start_date),
            le("CloseDate", end_date),
        ]
        if property_type:
            clauses.append(eq("PropertyType", property_type))

        payload = await spark.get(
            "listings/nearby",
            params=clean_params(
                {
                    "_lat": latitude,
                    "_lon": longitude,
                    "_distance": radius_miles,
                    "_units": "miles",
                    "_filter": combine_and(clauses),
                    "_limit": clamp_limit(limit),
                    "_pagination": 1,
                    "_orderby": "-CloseDate",
                }
            ),
        )
        result = compact_listing_result(payload)
        result["Subject"] = subject
        result["ComparableCriteria"] = {
            "radius_miles": radius_miles,
            "start_date": start_date,
            "end_date": end_date,
            "property_type": property_type,
        }
        return result

    @mcp.tool()
    async def get_market_statistics(
        area_type: AreaType = Field(..., description="Either 'city' or 'zip'."),
        area_value: str = Field(..., description="City name or ZIP/postal code."),
        property_type_code: str | None = Field(
            None, description="Optional Spark PropertyType MlsCode."
        ),
    ) -> dict[str, Any]:
        """Get market stats: median price, DOM, list-to-sale ratio, inventory count."""
        base_params = _market_location_params(area_type, area_value, property_type_code)
        payloads = {
            "price": await spark.get(
                "marketstatistics/price",
                params={**base_params, "Options": "ActiveMedianListPrice,SoldMedianSoldPrice"},
            ),
            "dom": await spark.get(
                "marketstatistics/dom",
                params={**base_params, "Options": "AverageDom,AverageCdom"},
            ),
            "ratio": await spark.get(
                "marketstatistics/ratio",
                params={**base_params, "Options": "SaleToListPriceRatio"},
            ),
            "inventory": await spark.get(
                "marketstatistics/inventory",
                params={**base_params, "Options": "ActiveListings,SoldListings"},
            ),
        }
        return compact_market_stats(payloads)

    @mcp.tool()
    async def pull_active_vs_sold_trend(
        area_type: AreaType = Field(..., description="Either 'city' or 'zip'."),
        area_value: str = Field(..., description="City name or ZIP/postal code."),
        start_date: str | None = Field(None, description="Optional trend start date, YYYY-MM-DD."),
        end_date: str | None = Field(None, description="Optional trend end date, YYYY-MM-DD."),
        property_type_code: str | None = Field(
            None, description="Optional Spark PropertyType MlsCode."
        ),
    ) -> dict[str, Any]:
        """Pull active-vs-sold trend data for an area over a date range."""
        params = _market_location_params(area_type, area_value, property_type_code)
        if start_date:
            params["_from"] = start_date
        if end_date:
            params["_to"] = end_date
        params["Options"] = "ActiveListings,SoldListings"
        payload = await spark.get("marketstatistics/inventory", params=params)
        return cast(dict[str, Any], payload.get("D", payload))

    @mcp.tool()
    async def open_house_data_by_area(
        area_type: AreaType = Field(..., description="Either 'city' or 'zip'."),
        area_value: str = Field(..., description="City name or ZIP/postal code."),
        start_date: str | None = Field(
            None, description="Optional YYYY-MM-DD; upcoming open houses only."
        ),
        end_date: str | None = Field(
            None, description="Optional YYYY-MM-DD; upcoming open houses only."
        ),
        limit: int = Field(10, ge=1, le=25),
    ) -> dict[str, Any]:
        """Pull upcoming open house data by area.

        Uses the Listings API OpenHouses expansion / hot-sheet parameter. For arbitrary
        historical date ranges, verify whether the client's ARMLS key has RESO OpenHouse
        access and add a RESO-specific implementation.
        """
        clauses = [eq("MlsStatus", "Active")]
        if area_type == "city":
            clauses.append(eq("City", area_value))
        else:
            clauses.append(eq("PostalCode", area_value))

        open_house_window = _open_house_window_days(start_date, end_date)
        payload = await spark.get(
            "listings",
            params=clean_params(
                {
                    "_filter": combine_and(clauses),
                    "_limit": clamp_limit(limit),
                    "_pagination": 1,
                    "_expand": "OpenHouses",
                    "OpenHouses": open_house_window,
                }
            ),
        )
        compact = compact_listing_result(
            payload,
            fields=[
                "ListingId",
                "ListingKey",
                "MlsStatus",
                "ListPrice",
                "City",
                "PostalCode",
                "StreetNumber",
                "StreetName",
                "StreetSuffix",
                "OpenHouses",
                "Latitude",
                "Longitude",
            ],
        )
        return compact


def _market_location_params(
    area_type: AreaType,
    area_value: str,
    property_type_code: str | None,
) -> dict[str, Any]:
    return clean_params(
        {
            "LocationField": "City" if area_type == "city" else "PostalCode",
            "LocationValue": area_value,
            "PropertyTypeCode": property_type_code,
        }
    )


async def _resolve_address_coordinates(spark: SparkBackend, address: str) -> dict[str, Any] | None:
    """Best-effort subject lookup.

    ARMLS may expose address fields differently. Codex should verify the searchable
    address field in /listing meta/standard fields once real credentials are available.
    """
    try:
        payload = await spark.get(
            "listings",
            params={
                "_filter": f"UnparsedAddress Eq contains({spark_string(address)})",
                "_limit": 1,
            },
        )
    except SparkApiError:
        return None

    results = payload.get("D", payload).get("Results") or []
    if not results:
        return None

    standard_fields = results[0].get("StandardFields") or {}
    lat = standard_fields.get("Latitude")
    lon = standard_fields.get("Longitude")
    if lat is None or lon is None:
        return None
    return {
        "latitude": float(lat),
        "longitude": float(lon),
        "matched_listing_id": standard_fields.get("ListingId"),
        "matched_listing_key": standard_fields.get("ListingKey"),
    }


def _open_house_window_days(start_date: str | None, end_date: str | None) -> int | str:
    """Spark listings hot-sheet OpenHouses supports 1..30 days or 'all'."""
    if not end_date:
        return 30
    try:
        end = date.fromisoformat(end_date)
        today = datetime.utcnow().date()
        return max(1, min((end - today).days + 1, 30))
    except ValueError:
        return 30

from typing import Any

from armls_mcp.config import Settings
from armls_mcp.spark_client import SparkClient


def make_settings(**kwargs: Any) -> Settings:
    return Settings(**kwargs)


def test_session_signature_matches_spark_docs_example() -> None:
    settings = make_settings(SPARK_API_KEY="abcd", SPARK_API_SECRET="1234")
    client = SparkClient(settings)
    assert client.session_signature() == "2fde9e59147081ad4e39382e1f809710"


def test_authenticated_signature_is_stable_regardless_param_order() -> None:
    settings = make_settings(SPARK_API_KEY="abcd", SPARK_API_SECRET="1234")
    client = SparkClient(settings)
    params_a = {
        "AuthToken": "9876",
        "name": "John Contact",
        "email": "contact@fbsdata.com",
        "phone": "555-5555",
        "group": "IDX Lead",
    }
    params_b = dict(reversed(list(params_a.items())))
    assert client.request_signature(
        service_path="/v1/contacts", params=params_a
    ) == client.request_signature(service_path="/v1/contacts", params=params_b)


def test_request_signature_ignores_existing_api_sig_and_sorts_repeated_values() -> None:
    settings = make_settings(SPARK_API_KEY="abcd", SPARK_API_SECRET="1234")
    client = SparkClient(settings)
    params_a = {"AuthToken": "9876", "Feature": ["Pool", "Garage"], "ApiSig": "ignored"}
    params_b = {"Feature": ["Garage", "Pool"], "AuthToken": "9876"}

    assert client.request_signature(
        service_path="/v1/listings", params=params_a
    ) == client.request_signature(service_path="/v1/listings", params=params_b)

from armls_mcp.server import is_authorized_bearer_header


def test_bearer_auth_is_disabled_without_expected_token() -> None:
    assert is_authorized_bearer_header("", None) is True


def test_bearer_auth_accepts_exact_token() -> None:
    assert is_authorized_bearer_header("Bearer demo-token", "demo-token") is True


def test_bearer_auth_rejects_missing_or_wrong_token() -> None:
    assert is_authorized_bearer_header("", "demo-token") is False
    assert is_authorized_bearer_header("Basic demo-token", "demo-token") is False
    assert is_authorized_bearer_header("Bearer wrong-token", "demo-token") is False

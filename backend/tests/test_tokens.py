"""What a personal API token may do (security.token_allows), without a database."""

import pytest

from app.security import is_admin, token_allows

ALL = ["read", "control", "write"]


@pytest.mark.parametrize(
    ("scopes", "method", "path", "refused"),
    [
        (["read"], "GET", "/api/v1/tracks", None),
        (["read"], "GET", "/api/v1/remote/devices", None),
        (["read"], "POST", "/api/v1/remote/command", "token_scope"),
        (["read", "control"], "POST", "/api/v1/remote/command", None),
        (["read", "control"], "POST", "/api/v1/playlists", "token_scope"),
        (ALL, "POST", "/api/v1/playlists", None),
        (ALL, "PUT", "/api/v1/favorites/1", None),
        # never with a token, whatever its scopes
        (ALL, "DELETE", "/api/v1/playlists/1", "token_forbidden"),
        (ALL, "GET", "/api/v1/admin/users", "token_forbidden"),
        (ALL, "POST", "/api/v1/admin/scan", "token_forbidden"),
        (ALL, "GET", "/api/v1/me/tokens", "token_forbidden"),
        (ALL, "POST", "/api/v1/me/tokens", "token_forbidden"),
        (ALL, "POST", "/api/v1/auth/login", "token_forbidden"),
        (ALL, "POST", "/api/v1/auth/password", "token_forbidden"),
        (["read"], "GET", "/api/v1/auth/me", None),
    ],
)
def test_token_allows(scopes, method, path, refused):
    assert token_allows(scopes, method, path) == refused


def test_an_admin_with_a_token_is_not_an_admin():
    class U:
        is_admin = True

    user = U()
    assert is_admin(user) is True
    user.via_token = True
    assert is_admin(user) is False

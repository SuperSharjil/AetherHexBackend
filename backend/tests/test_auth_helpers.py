from app.core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_access_token_round_trip():
    token = create_access_token({"sub": "42"})
    payload = decode_token(token)

    assert payload is not None
    assert payload["sub"] == "42"


def test_invalid_token_returns_none():
    assert decode_token("not-a-valid-token") is None


def test_password_hashing():
    hashed = hash_password("correct horse battery staple")

    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("wrong password", hashed)

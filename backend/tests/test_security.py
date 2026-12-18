from app.common.security import (
    hash_password,
    hash_session_token,
    new_session_token,
    password_needs_rehash,
    verify_password,
)


def test_hash_password_uses_argon2id_and_salt() -> None:
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")
    assert first.startswith("$argon2id$")
    assert second.startswith("$argon2id$")
    assert first != second


def test_verify_password() -> None:
    password_hash = hash_password("s3cret-pass")
    assert verify_password(password_hash, "s3cret-pass") is True
    assert verify_password(password_hash, "wrong-pass") is False


def test_verify_password_rejects_bad_hash_and_empty_password() -> None:
    assert verify_password("not-a-hash", "anything") is False
    assert verify_password("", "anything") is False
    try:
        hash_password("")
    except ValueError:
        pass
    else:
        raise AssertionError("empty password must be rejected")


def test_password_needs_rehash() -> None:
    password_hash = hash_password("s3cret-pass")
    assert password_needs_rehash(password_hash) is False
    assert password_needs_rehash("not-a-hash") is True


def test_session_tokens_are_opaque_and_hashed() -> None:
    first = new_session_token()
    second = new_session_token()
    assert first != second
    assert len(first) >= 40
    digest = hash_session_token(first)
    assert len(digest) == 64
    assert digest != first
    assert digest == hash_session_token(first)

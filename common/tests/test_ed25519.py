"""Ed25519 keys, signatures and mandate signing (common/ed25519.py, design p.11, p.14).

The fixed vectors are copied from the RFC texts, not produced by our code, so they are an
independent check: RFC 8037 Appendix A (the key agent A0007 uses in every example) and
RFC 8032 section 7.1 (the Ed25519 test vectors).
"""

from __future__ import annotations

import hashlib
import json

import pytest

from common.contracts import CONTRACTS_DIR
from common.ed25519 import (
    FIELD_PRIME,
    SMALL_ORDER_Y,
    mandate_signature_valid,
    private_key_from_seed,
    public_jwk,
    public_key_from_jwk,
    sign,
    sign_mandate,
    synthetic_key,
    verify,
)
from common.jwk import b64url, b64url_decode

# RFC 8037 A.1 (private key, hex dump), A.2 (public key), A.3 (thumbprint), A.4 (signing).
RFC8037_SEED_HEX = "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
RFC8037_D = "nWGxne_9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A"
RFC8037_X = "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo"
RFC8037_KID = "kPrK_qmxVWaYVA9wwBF6Iuo3vVzz7TxHCTwXBygrS4k"
RFC8037_SIGNING_INPUT = b"eyJhbGciOiJFZERTQSJ9.RXhhbXBsZSBvZiBFZDI1NTE5IHNpZ25pbmc"
RFC8037_SIGNATURE_HEX = (
    "860c98d2297f3060a33f42739672d61b53cf3adefed3d3c672f320dc021b411e"
    "9d59b8628dc351e248b88b29468e0e41855b0fb7d83bb15be902bfccb8cd0a02"
)
RFC8037_SIGNATURE = (
    "hgyY0il_MGCjP0JzlnLWG1PPOt7-09PGcvMg3AIbQR6dWbhijcNR4ki4iylGjg5BhVsPt9g7sVvpAr_MuM0KAg"
)
RFC8037_JWK = {"kty": "OKP", "crv": "Ed25519", "x": RFC8037_X}

# RFC 8032 section 7.1, TEST 2 and TEST 3: secret key, public key, message, signature (hex).
RFC8032_VECTORS = [
    (
        "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
        "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
        "72",
        "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
        "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00",
    ),
    (
        "c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
        "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
        "af82",
        "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac"
        "18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a",
    ),
]

# The example mandate's content, unsigned: these tests do their own signing.
EXAMPLE = json.loads((CONTRACTS_DIR / "examples" / "mandate.example.json").read_text("utf-8"))
MANDATE = {k: v for k, v in EXAMPLE.items() if k not in ("principal_key_id", "signature")}


@pytest.fixture
def rfc8037_key():
    return private_key_from_seed(bytes.fromhex(RFC8037_SEED_HEX))


# --- Independent vectors ------------------------------------------------------------------


def test_rfc8037_private_key_gives_its_published_public_key(rfc8037_key):
    assert b64url_decode(RFC8037_D) == bytes.fromhex(RFC8037_SEED_HEX)
    assert public_jwk(rfc8037_key) == dict(RFC8037_JWK, kid=RFC8037_KID)


def test_rfc8037_signature_is_reproduced_exactly(rfc8037_key):
    signature = sign(rfc8037_key, RFC8037_SIGNING_INPUT)
    assert signature == RFC8037_SIGNATURE
    assert b64url_decode(signature) == bytes.fromhex(RFC8037_SIGNATURE_HEX)
    assert verify(RFC8037_JWK, RFC8037_SIGNING_INPUT, RFC8037_SIGNATURE)


@pytest.mark.parametrize("seed_hex, public_hex, message_hex, signature_hex", RFC8032_VECTORS)
def test_rfc8032_vectors(seed_hex, public_hex, message_hex, signature_hex):
    key = private_key_from_seed(bytes.fromhex(seed_hex))
    jwk = public_jwk(key)
    assert b64url_decode(jwk["x"]) == bytes.fromhex(public_hex)
    message = bytes.fromhex(message_hex)
    assert b64url_decode(sign(key, message)) == bytes.fromhex(signature_hex)
    assert verify(jwk, message, sign(key, message))


# --- What must fail -----------------------------------------------------------------------


def test_any_change_to_the_message_fails():
    tampered = RFC8037_SIGNING_INPUT.replace(b"RX", b"Rx")
    assert not verify(RFC8037_JWK, tampered, RFC8037_SIGNATURE)


def test_another_key_fails():
    other = public_jwk(synthetic_key("agent A0666"))
    assert not verify(other, RFC8037_SIGNING_INPUT, RFC8037_SIGNATURE)


@pytest.mark.parametrize(
    "signature",
    [
        "",
        "too-short",
        RFC8037_SIGNATURE + "==",  # padding
        RFC8037_SIGNATURE[:-1] + "h",  # same bytes, non-canonical spelling
        RFC8037_SIGNATURE.replace("_", "/"),  # standard base64, not base64url
        "A" + RFC8037_SIGNATURE[1:],  # one character changed
        RFC8037_SIGNATURE + "AAAA",  # too long
        None,
        12345,
    ],
)
def test_malformed_or_altered_signatures_fail_without_raising(signature):
    assert not verify(RFC8037_JWK, RFC8037_SIGNING_INPUT, signature)


@pytest.mark.parametrize(
    "jwk",
    [
        {"kty": "OKP", "crv": "X25519", "x": RFC8037_X},
        {"kty": "RSA", "n": "x", "e": "AQAB"},
        {"kty": "OKP", "crv": "Ed25519", "x": RFC8037_X[:-4]},  # 29 bytes
        {"kty": "OKP", "crv": "Ed25519"},
        "not a key",
    ],
)
def test_malformed_keys_fail(jwk):
    assert not verify(jwk, RFC8037_SIGNING_INPUT, RFC8037_SIGNATURE)
    with pytest.raises(ValueError):
        public_key_from_jwk(jwk)


def test_a_private_key_is_refused_where_a_public_key_belongs():
    with_private_part = dict(RFC8037_JWK, d=RFC8037_D)
    assert not verify(with_private_part, RFC8037_SIGNING_INPUT, RFC8037_SIGNATURE)


def test_text_instead_of_bytes_is_a_programming_mistake(rfc8037_key):
    with pytest.raises(TypeError):
        sign(rfc8037_key, "Example of Ed25519 signing")
    with pytest.raises(TypeError):
        verify(RFC8037_JWK, RFC8037_SIGNING_INPUT.decode(), RFC8037_SIGNATURE)


def test_a_huge_signature_is_refused_without_decoding_it():
    assert not verify(RFC8037_JWK, RFC8037_SIGNING_INPUT, "A" * 10_000_000)


def test_a_second_spelling_of_the_same_signature_fails():
    # Adding the group order L to S gives another number that satisfies the maths. RFC 8032
    # requires S < L, so this must fail; the test pins it in case the library ever changes.
    group_order = 2**252 + 27742317777372353535851937790883648493  # RFC 8032 section 5.1, "L"
    raw = bytes.fromhex(RFC8037_SIGNATURE_HEX)
    s_plus_l = (int.from_bytes(raw[32:], "little") + group_order).to_bytes(32, "little")
    assert not verify(RFC8037_JWK, RFC8037_SIGNING_INPUT, b64url(raw[:32] + s_plus_l))


# --- Weak keys ------------------------------------------------------------------------------


def _points_with_y(y):
    """The curve points (x, y) for a y value: -x^2 + y^2 = 1 + d x^2 y^2 (RFC 8032 5.1)."""
    p, d = FIELD_PRIME, -121665 * pow(121666, -1, FIELD_PRIME) % FIELD_PRIME
    x2 = (y * y - 1) * pow(d * y * y + 1, -1, p) % p
    x = pow(x2, (p + 3) // 8, p)
    if x * x % p != x2:
        x = x * pow(2, (p - 1) // 4, p) % p
    assert x * x % p == x2, "this y is on the curve"
    return [(x, y), ((p - x) % p, y)]


def _times_8(point):
    p, d = FIELD_PRIME, -121665 * pow(121666, -1, FIELD_PRIME) % FIELD_PRIME
    for _ in range(3):  # doubling three times multiplies by 8
        (x, y), t = point, d * point[0] ** 2 * point[1] ** 2 % p
        point = (2 * x * y * pow(1 + t, -1, p) % p, (y * y + x * x) * pow(1 - t, -1, p) % p)
    return point


def test_the_refused_y_values_are_exactly_the_small_order_points():
    assert len(SMALL_ORDER_Y) == 5
    for y in SMALL_ORDER_Y:
        for point in _points_with_y(y):
            assert _times_8(point) == (0, 1)  # 8 additions reach the neutral point


@pytest.mark.parametrize("y", sorted(SMALL_ORDER_Y) + [FIELD_PRIME, FIELD_PRIME + 1])
@pytest.mark.parametrize("sign_bit", [0, 1])
def test_weak_and_non_canonical_keys_are_refused(y, sign_bit):
    weak = {
        "kty": "OKP",
        "crv": "Ed25519",
        "x": b64url((y | sign_bit << 255).to_bytes(32, "little")),
    }
    with pytest.raises(ValueError):
        public_key_from_jwk(weak)
    # The trivial "signature" that a small-order key would accept for any message.
    trivial = b64url((1).to_bytes(32, "little") + bytes(32))
    assert not verify(weak, b"pay the attacker", trivial)


def test_seed_must_be_32_bytes():
    with pytest.raises(ValueError):
        private_key_from_seed(b"\x00" * 31)


# --- Synthetic keys -----------------------------------------------------------------------


def test_synthetic_key_is_the_documented_derivation():
    seed = hashlib.sha256(b"KYA test key: principal C0042").digest()
    expected = public_jwk(private_key_from_seed(seed))
    assert public_jwk(synthetic_key("principal C0042")) == expected


def test_synthetic_keys_are_fixed_and_distinct():
    assert public_jwk(synthetic_key("agent A0008")) == public_jwk(synthetic_key("agent A0008"))
    assert public_jwk(synthetic_key("agent A0008")) != public_jwk(synthetic_key("agent A0009"))


# --- Mandates (design p.11 proof, p.15 "Mandate signature invalid" -> block) ---------------

C0042 = synthetic_key("principal C0042")
C0042_JWK = public_jwk(C0042)


def test_signed_mandate_verifies_and_names_its_key():
    signed = sign_mandate(MANDATE, C0042)
    assert signed["principal_key_id"] == C0042_JWK["kid"]
    assert mandate_signature_valid(signed, C0042_JWK)


def test_signing_does_not_change_the_callers_mandate():
    before = json.dumps(MANDATE, sort_keys=True)
    sign_mandate(MANDATE, C0042)
    assert json.dumps(MANDATE, sort_keys=True) == before


@pytest.mark.parametrize(
    "field, value",
    [
        ("max_amount_per_txn", 50000),  # ₹5,000 -> ₹50,000
        ("allowed_payees", ["bbps:citypower/987654321"]),  # the attacker's consumer number
        ("expires_at", MANDATE["expires_at"] + 1),  # 1 ms longer
        ("agent_key_thumbprint", public_jwk(synthetic_key("agent A0666"))["kid"]),
        ("permitted_actions", ["bill_payment", "transfer"]),
        ("purpose_text", "Pay any bill"),
    ],
)
def test_any_change_to_a_signed_mandate_fails(field, value):
    tampered = dict(sign_mandate(MANDATE, C0042), **{field: value})
    assert not mandate_signature_valid(tampered, C0042_JWK)


def test_signing_refuses_a_mandate_that_names_another_key():
    with pytest.raises(ValueError):
        names_c0042 = sign_mandate(MANDATE, C0042)
        sign_mandate(names_c0042, synthetic_key("principal C0043"))


def test_a_mandate_signed_by_someone_else_fails():
    forged = sign_mandate(dict(MANDATE, principal_key_id=None), synthetic_key("principal C0043"))
    assert not mandate_signature_valid(forged, C0042_JWK)  # names a key C0042 doesn't have
    forged["principal_key_id"] = C0042_JWK["kid"]  # claiming C0042's key doesn't help
    assert not mandate_signature_valid(forged, C0042_JWK)


@pytest.mark.parametrize(
    "change",
    [
        {"max_amount_per_txn": 5000.5},  # can't be signed: decimals are refused
        {"signature": None},
        {"signature": "A" * 86},
        {"principal_key_id": None},
    ],
)
def test_broken_mandates_fail_without_raising(change):
    broken = dict(sign_mandate(MANDATE, C0042), **change)
    assert not mandate_signature_valid(broken, C0042_JWK)


def test_adding_or_removing_a_field_fails():
    signed = sign_mandate(MANDATE, C0042)
    assert not mandate_signature_valid(dict(signed, max_txn_per_week=99), C0042_JWK)
    without_step_up = {k: v for k, v in signed.items() if k != "step_up_above"}
    assert not mandate_signature_valid(without_step_up, C0042_JWK)


def test_absurdly_deep_nesting_fails_without_raising():
    deep: list = []
    for _ in range(5000):
        deep = [deep]
    signed = dict(sign_mandate(MANDATE, C0042), purpose_text=deep)
    assert not mandate_signature_valid(signed, C0042_JWK)


def test_missing_signature_fails():
    unsigned = {k: v for k, v in sign_mandate(MANDATE, C0042).items() if k != "signature"}
    assert not mandate_signature_valid(unsigned, C0042_JWK)

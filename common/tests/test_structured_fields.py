"""The RFC 8941 subset used by request signatures (common/structured_fields.py).

The header values below are copied from RFC 9421 Appendix B.2.6 (with the RFC 8792 line
wrapping undone) and from the B.2 test request's Content-Digest.
"""

from __future__ import annotations

import base64

import pytest

from common.structured_fields import (
    InnerList,
    parse_dictionary,
    serialize_byte_sequence,
    serialize_inner_list,
    serialize_params,
    serialize_string,
)

B26_INPUT = (
    'sig-b26=("date" "@method" "@path" "@authority" "content-type" "content-length")'
    ';created=1618884473;keyid="test-key-ed25519"'
)
B26_SIGNATURE = (
    "sig-b26=:wqcAqbmYJ2ji2glfAMaRy4gruYYnx2nEFN2HN6jrnDnQCK1"
    "u02Gb04v9EDgwUPiu4A0w6vuQv5lIp5WPpBKRCw==:"
)
B26_COVERED = ("date", "@method", "@path", "@authority", "content-type", "content-length")
B2_DIGEST = (
    "sha-512=:WZDPaVn/7XgHaAy8pmojAkGWoRx2UFChF41A2svX+T"
    "aPm+AbwAgBWnrIiYllu7BNNyealdVLvRwEmTHWXvJwew==:"
)


def test_reads_the_rfc_signature_input():
    members = parse_dictionary(B26_INPUT)
    assert members == {
        "sig-b26": InnerList(B26_COVERED, (("created", 1618884473), ("keyid", "test-key-ed25519")))
    }


def test_writing_it_back_gives_the_rfc_text():
    inner = parse_dictionary(B26_INPUT)["sig-b26"]
    assert "sig-b26=" + serialize_inner_list(inner) == B26_INPUT


def test_reads_byte_sequences():
    signature = parse_dictionary(B26_SIGNATURE)["sig-b26"]
    assert len(signature) == 64
    assert "sig-b26=" + serialize_byte_sequence(signature) == B26_SIGNATURE
    assert len(parse_dictionary(B2_DIGEST)["sha-512"]) == 64


def test_several_members_and_optional_spaces():
    text = 'a=("x");n=1 ,\tb=:AAE=:'
    assert parse_dictionary(text) == {"a": InnerList(("x",), (("n", 1),)), "b": b"\x00\x01"}
    assert parse_dictionary('  a=( "x"  "y" )  ') == {"a": InnerList(("x", "y"), ())}


def test_strings_escape_quotes_and_backslashes():
    assert serialize_string('say "hi" \\ bye') == '"say \\"hi\\" \\\\ bye"'
    assert parse_dictionary('a=("say \\"hi\\" \\\\ bye")')["a"].items == ('say "hi" \\ bye',)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "a",  # a bare key (boolean true) is not a shape we use
        "a=tok",  # tokens are not used
        'a="x"',  # a lone string member is not used
        "a=1",  # nor a lone number
        'a=("x");p',  # a bare parameter
        'a=("x");p=tok',  # a token parameter
        'a=("x";sf)',  # parameters on a list item
        'a=("x""y")',  # items must be separated by a space
        'a=("x"',  # unclosed list
        'a=("x),',  # unclosed string
        'a=("x") , ',  # trailing comma
        'a=("x"),a=("y")',  # the same key twice
        'a=("x");n=1;n=2',  # the same parameter twice
        'A=("x")',  # keys are lower case
        'a=("\\x")',  # only \" and \\ may be escaped
        'a=("é")',  # strings are ASCII
        'a=("tab\there")',  # no control characters
        'a=("x");n=1234567890123456',  # more than 15 digits
        "a=:AB==:",  # same byte as AA== but spelled differently
        "a=:A=:",  # not base64
        "a=:AA==",  # unclosed byte sequence
        "a=:AA==:;p=1",  # parameters on a byte sequence
        None,
    ],
)
def test_refuses_everything_outside_the_subset(text):
    with pytest.raises(ValueError):
        parse_dictionary(text)


@pytest.mark.parametrize(
    "params",
    [
        [("created", True)],  # bool is not a whole number here
        [("created", 1.5)],
        [("created", 10**15)],
        [("Key", 1)],
        [("keyid", "é")],
    ],
)
def test_refuses_to_write_what_it_could_not_read(params):
    with pytest.raises(ValueError):
        serialize_params(params)


def test_byte_sequences_use_standard_base64_with_padding():
    data = bytes(range(250, 256))
    assert serialize_byte_sequence(data) == ":" + base64.b64encode(data).decode() + ":"

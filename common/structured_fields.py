"""The small part of RFC 8941 (Structured Field Values for HTTP) that request signatures use.

RFC 9421 writes its two headers as structured-field dictionaries:

    Signature-Input: sig1=("@method" "@authority");created=1618884473;keyid="k1"
    Signature: sig1=:wqcAqbmY...Cw==:

and RFC 9530 writes Content-Digest the same way (sha-256=:...:). This file writes and reads
exactly those shapes and refuses everything else:
- a dictionary member is either a list of strings with parameters, or a byte sequence;
- a parameter value is a whole number or a string.

Refusing the rest keeps the parser small enough to check by hand. Our checker treats anything
refused as a malformed signature, never as a verified one. Two deliberate strictnesses beyond
RFC 8941: a repeated dictionary key or parameter is refused (RFC 8941 keeps the last one, which
lets two parties read one header differently), and so is a non-canonical base64 spelling.
"""

from __future__ import annotations

import base64
import binascii
import re
from dataclasses import dataclass

Param = tuple[str, int | str]

_KEY = re.compile(r"[a-z*][a-z0-9_.*-]*")
_INTEGER = re.compile(r"-?[0-9]{1,15}")
_BASE64 = re.compile(r"[A-Za-z0-9+/=]*")
MAX_INTEGER = 999_999_999_999_999  # RFC 8941: at most 15 digits


@dataclass(frozen=True)
class InnerList:
    """A parenthesised list of strings with parameters: ("@method" "@path");created=1."""

    items: tuple[str, ...]
    params: tuple[Param, ...]


# --- Writing ----------------------------------------------------------------------------------


def serialize_string(text: str) -> str:
    if not isinstance(text, str) or any(not " " <= char <= "~" for char in text):
        raise ValueError(f"a structured-field string holds printable ASCII only: {text!r}")
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def check_key(name: str) -> str:
    """A dictionary key or parameter name: lower case letters, digits and _ - . * (RFC 8941)."""
    if not isinstance(name, str) or not _KEY.fullmatch(name):
        raise ValueError(f"not a structured-field key: {name!r}")
    return name


def serialize_params(params: list[Param] | tuple[Param, ...]) -> str:
    parts = []
    for key, value in params:
        check_key(key)
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError(f"parameter {key} must be a whole number or a string")
        if isinstance(value, int) and abs(value) > MAX_INTEGER:
            raise ValueError(f"parameter {key} is too large")
        text = str(value) if isinstance(value, int) else serialize_string(value)
        parts.append(f";{key}={text}")
    return "".join(parts)


def serialize_inner_list(inner: InnerList) -> str:
    return (
        "("
        + " ".join(serialize_string(item) for item in inner.items)
        + ")"
        + (serialize_params(inner.params))
    )


def serialize_byte_sequence(data: bytes) -> str:
    return ":" + base64.b64encode(data).decode("ascii") + ":"


# --- Reading ----------------------------------------------------------------------------------


class _Reader:
    """Walks through a header value one character at a time."""

    def __init__(self, text: str) -> None:
        if not isinstance(text, str):
            raise ValueError("a header value must be text")
        self.text = text.strip(" \t")
        self.pos = 0

    def peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def take(self, expected: str) -> None:
        if self.peek() != expected:
            raise ValueError(f"expected {expected!r} at position {self.pos} of {self.text!r}")
        self.pos += 1

    def skip(self, characters: str) -> None:
        while self.peek() and self.peek() in characters:
            self.pos += 1

    def match(self, pattern: re.Pattern[str], what: str) -> str:
        found = pattern.match(self.text, self.pos)
        if not found or not found.group():
            raise ValueError(f"expected {what} at position {self.pos} of {self.text!r}")
        self.pos = found.end()
        return found.group()


def _read_string(reader: _Reader) -> str:
    reader.take('"')
    chars = []
    while True:
        char = reader.peek()
        if char == "":
            raise ValueError("a string never ends")
        reader.pos += 1
        if char == '"':
            return "".join(chars)
        if char == "\\":
            char = reader.peek()
            if char not in ('"', "\\"):
                raise ValueError('only \\" and \\\\ may be escaped in a string')
            reader.pos += 1
        elif not " " <= char <= "~":
            raise ValueError("a string holds printable ASCII only")
        chars.append(char)


def _read_params(reader: _Reader) -> tuple[Param, ...]:
    params: list[Param] = []
    seen: set[str] = set()
    while reader.peek() == ";":
        reader.take(";")
        reader.skip(" ")
        key = reader.match(_KEY, "a parameter name")
        if key in seen:
            raise ValueError(f"parameter {key} appears twice")
        seen.add(key)
        reader.take("=")
        if reader.peek() == '"':
            params.append((key, _read_string(reader)))
        else:
            params.append((key, int(reader.match(_INTEGER, "a whole number or a string"))))
    return tuple(params)


def _read_inner_list(reader: _Reader) -> InnerList:
    reader.take("(")
    items: list[str] = []
    while True:
        reader.skip(" ")
        if reader.peek() == ")":
            reader.take(")")
            return InnerList(tuple(items), _read_params(reader))
        items.append(_read_string(reader))
        if reader.peek() not in (" ", ")"):
            raise ValueError("list items are separated by spaces and carry no parameters here")


def _read_byte_sequence(reader: _Reader) -> bytes:
    reader.take(":")
    text = _BASE64.match(reader.text, reader.pos).group()
    reader.pos += len(text)
    reader.take(":")
    try:
        data = base64.b64decode(text, validate=True)
    except binascii.Error as error:
        raise ValueError(f"not base64: {text!r}") from error
    if base64.b64encode(data).decode("ascii") != text:
        raise ValueError(f"not the canonical base64 spelling: {text!r}")
    return data


def parse_dictionary(text: str) -> dict[str, InnerList | bytes]:
    """Read a dictionary whose members are inner lists of strings, or byte sequences."""
    reader = _Reader(text)
    members: dict[str, InnerList | bytes] = {}
    while True:
        key = reader.match(_KEY, "a member name")
        if key in members:
            raise ValueError(f"member {key} appears twice")
        reader.take("=")
        if reader.peek() == "(":
            members[key] = _read_inner_list(reader)
        else:
            members[key] = _read_byte_sequence(reader)
        reader.skip(" \t")
        if reader.peek() == "":
            return members
        reader.take(",")
        reader.skip(" \t")
        if reader.peek() == "":
            raise ValueError("a dictionary can't end with a comma")

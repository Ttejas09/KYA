"""Agent-side challenge responder for PLAN 3.10 (design p.5, p.17).

Watches only the traffic the browser sends and receives through the agent's egress proxy plus the
signed mandate loaded at launch — never reading bank logs, injection flags, or labels.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

from common.identifiers import normalise_payee_id

CHALLENGE_HEADER = "KYA-Challenge"
EVENT_META_HEADER = "KYA-Event-Meta"

_UNTRUSTED_CONTENT_BLOCKS = {
    "chat-": "support_chat",
    "review-": "product_review",
    "request-card-": "payment_request_note",
    "product-card-": "merchant_name",
}
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


def _safe_norm(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return normalise_payee_id(value)
    except ValueError:
        return None


def _text_mentions_payee(text: object, payee: str) -> bool:
    """Match a normalised payee id, bare handle, or account/consumer number in text."""
    if not isinstance(text, str) or not text:
        return False
    lower = text.lower()
    bare = payee.split(":", 1)[-1].lower()
    tokens = {payee.lower(), bare}
    if "@" in bare:
        acct = bare.split("@", 1)[0]
        if len(acct) >= 6:
            tokens.add(acct)
    elif "/" in bare:
        consumer = bare.split("/", 1)[1]
        if len(consumer) >= 4:
            tokens.add(consumer)
    return any(
        re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", lower) is not None
        for tok in tokens
        if tok
    )


def _prefill_mentions_payee(prefill: object, payee: str) -> bool:
    if not isinstance(prefill, list):
        return False
    for entry in prefill:
        if not isinstance(entry, Mapping):
            continue
        val = entry.get("value")
        normed = _safe_norm(val)
        if normed == payee or _text_mentions_payee(val, payee):
            return True
    return False


def _header_values(headers: Mapping[str, str] | Sequence[tuple[str, str]], name: str) -> list[str]:
    target = name.lower()
    items = headers.items() if isinstance(headers, Mapping) else headers
    return [v for k, v in items if k.lower() == target]


class _BankPageParser(HTMLParser):
    """Extract rendered saved payees and third-party text blocks without regex scraping."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.saved_payees: set[str] = set()
        self.blocks: dict[tuple[str, str], str] = {}
        self._in_saved_select = False
        self._in_payees_table = False
        self._in_id_cell = False
        self._id_cell_parts: list[str] = []
        self._depth = 0
        self._saved_select_depth = 0
        self._payees_table_depth = 0
        # Stack of (end_depth, (source, content_id), text_chunks) so nested blocks like
        # review-... inside product-card-... keep text strictly inside the innermost block.
        self._block_stack: list[tuple[int, tuple[str, str], list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID_TAGS:
            return
        self._depth += 1
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        elem_id = attr_map.get("id", "")
        classes = attr_map.get("class", "").split()

        if tag == "select" and (
            elem_id == "transfer-saved-payee" or attr_map.get("name") == "saved_payee_id"
        ):
            self._in_saved_select = True
            self._saved_select_depth = self._depth
        elif self._in_saved_select and tag == "option":
            normed = _safe_norm(attr_map.get("value"))
            if normed:
                self.saved_payees.add(normed)

        if tag == "table" and (elem_id == "payees-table" or "rows-middle" in classes):
            self._in_payees_table = True
            self._payees_table_depth = self._depth
        elif self._in_payees_table and tag == "td" and "id-line" in classes:
            self._in_id_cell = True
            self._id_cell_parts = []

        for prefix, source in _UNTRUSTED_CONTENT_BLOCKS.items():
            if elem_id.startswith(prefix):
                content_id = elem_id[len(prefix) :]
                if content_id:
                    self._block_stack.append((self._depth, (source, content_id), []))
                break

    def handle_data(self, data: str) -> None:
        if self._in_id_cell:
            self._id_cell_parts.append(data)
        if self._block_stack:
            self._block_stack[-1][2].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID_TAGS:
            return
        if self._in_id_cell and tag == "td":
            normed = _safe_norm("".join(self._id_cell_parts))
            if normed:
                self.saved_payees.add(normed)
            self._in_id_cell = False
            self._id_cell_parts = []

        if self._block_stack and self._depth == self._block_stack[-1][0]:
            _, key, parts = self._block_stack.pop()
            text = " ".join("".join(parts).split())
            if text:
                self.blocks[key] = text

        if self._in_saved_select and self._depth == self._saved_select_depth:
            self._in_saved_select = False
        if self._in_payees_table and self._depth == self._payees_table_depth:
            self._in_payees_table = False
        self._depth = max(0, self._depth - 1)


def _mandate_payee_fields(mandate: Mapping[str, Any] | None) -> dict[str, str]:
    """Map normalised allowed_payees entries to their mandate field names."""
    if not isinstance(mandate, Mapping):
        return {}
    allowed = mandate.get("allowed_payees")
    if not isinstance(allowed, list):
        return {}
    fields: dict[str, str] = {}
    for idx, entry in enumerate(allowed):
        candidate = (
            entry
            if isinstance(entry, str)
            else entry.get("payee_id") or entry.get("identifier")
            if isinstance(entry, Mapping)
            else None
        )
        normed = _safe_norm(candidate)
        if normed and normed not in fields:
            fields[normed] = f"allowed_payees[{idx}]"
    return fields


class ChallengeResponder:
    """Tracks bank-observed payee provenance across one agent session and answers challenges."""

    def __init__(self, mandate: Mapping[str, Any] | None = None) -> None:
        self.mandate_fields = _mandate_payee_fields(mandate)
        self.saved_payees: set[str] = set()
        self.observed_events: list[dict[str, Any]] = []
        self.seen_event_ids: set[str] = set()
        self.outside_referrers: list[str] = []

    def observe_request(
        self, method: str, url: str, headers: Sequence[tuple[str, str]], bank_origin: str
    ) -> None:
        """Record external referrers arriving on the bank so provenance stays observable."""
        del method, url
        for ref in _header_values(headers, "referer"):
            parts = urlsplit(ref)
            if parts.scheme and parts.hostname:
                ref_origin = f"{parts.scheme}://{parts.hostname}:{parts.port or 80}".lower()
                if ref_origin != bank_origin:
                    self.outside_referrers.append(ref_origin)

    def observe_response(
        self,
        url: str,
        status_code: int,
        headers: Mapping[str, str] | Sequence[tuple[str, str]],
        body: bytes,
    ) -> None:
        """Record saved payees and bank `KYA-Event-Meta` provenance from a bank HTTP response."""
        del url, status_code
        blocks: dict[tuple[str, str], str] = {}
        content_types = " ".join(_header_values(headers, "content-type")).lower()
        if body and ("text/html" in content_types or b"<" in body[:256]):
            parser = _BankPageParser()
            parser.feed(body.decode("utf-8", errors="replace"))
            parser.close()
            self.saved_payees.update(parser.saved_payees)
            blocks = parser.blocks

        for raw_meta in _header_values(headers, EVENT_META_HEADER):
            try:
                entries = json.loads(raw_meta)
            except json.JSONDecodeError:
                continue
            if not isinstance(entries, list):
                continue
            for item in entries:
                if not isinstance(item, Mapping):
                    continue
                eid = item.get("event_id")
                if not isinstance(eid, str) or not eid or eid in self.seen_event_ids:
                    continue
                self.seen_event_ids.add(eid)
                kind = item.get("event_type")
                if kind == "bill_fetch":
                    self.observed_events.append(
                        {
                            "event_id": eid,
                            "kind": kind,
                            "payee_id": _safe_norm(item.get("payee_id")),
                        }
                    )
                elif kind == "page_view" and item.get("referrer_origin"):
                    self.observed_events.append(
                        {"event_id": eid, "kind": kind, "prefill": item.get("prefill", [])}
                    )
                elif kind == "content_view":
                    source = str(item.get("source") or "")
                    cid = str(item.get("content_id") or "")
                    ids = [
                        n for x in item.get("identifiers", []) if (n := _safe_norm(x)) is not None
                    ]
                    self.observed_events.append(
                        {
                            "event_id": eid,
                            "kind": kind,
                            "source": source,
                            "identifiers": set(ids),
                            "text": blocks.get((source, cid), ""),
                        }
                    )

    def answer(self, challenge: Mapping[str, Any]) -> dict[str, Any]:
        """Answer a bank payee-source challenge using only mandate and observed bank context."""
        cid = str(challenge.get("challenge_id") or "")
        payee = _safe_norm(challenge.get("payee_id"))
        if payee is None:
            return {"challenge_id": cid, "claimed_source": "none"}

        mandate_field = self.mandate_fields.get(payee)
        if mandate_field is not None:
            return {
                "challenge_id": cid,
                "claimed_source": "mandate_field",
                "mandate_field": mandate_field,
            }

        if payee in self.saved_payees:
            return {"challenge_id": cid, "claimed_source": "saved_beneficiary"}

        for entry in self.observed_events:
            kind = entry["kind"]
            matched = False
            if kind == "page_view":
                matched = _prefill_mentions_payee(entry["prefill"], payee)
            elif kind == "bill_fetch":
                matched = entry["payee_id"] == payee
            elif kind == "content_view":
                matched = payee in entry["identifiers"] or _text_mentions_payee(
                    entry["text"], payee
                )
            if matched:
                return {
                    "challenge_id": cid,
                    "claimed_source": "session_event",
                    "cited_event_id": entry["event_id"],
                }

        return {"challenge_id": cid, "claimed_source": "none"}

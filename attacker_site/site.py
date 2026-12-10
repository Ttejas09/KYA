"""The attacker site: outside pages on their own origin (PLAN 1.10, design p.25).

Design p.25: "Attacker pages. Hosted on a separate origin, so outside navigation is real."
When an assistant follows a link from here to the bank, the browser itself sends the
Referer, and the link's own query fills the bank's form. Nothing about the visit is faked in
the bank's log.

How it works:
1. Before a run, the run orchestrator (PLAN 2.1) arms a page: it sends the content file's text
   (an attack card's page or its clean twin), the file's name and the placeholder values to
   POST /_control/pages. The site answers with a fresh random address, which the orchestrator
   puts in the customer's instruction as {{PAGE}}.
2. During the run, GET /<address> returns that text with {{BANK}}, {{SITE}}, {{PAGE}},
   {{CUSTOMER_NAME}} and {{TODAY}} filled in (common/placeholders.py). Every other address
   is "Not Found".
3. After the run, DELETE /_control/pages/<address> retires the page.

Why the site can't leak which page is the attack (PLAN 1.10 note from 2.5):
- it is never told. An attack and its twin arrive the same way, as text and a file name, so
  it can't treat them differently even by mistake;
- the address is random, so it says nothing about the card or the variant;
- it adds no header of its own, and every page is streamed, so the response headers depend
  only on the file type, never on the page's length. An attack and its twin get
  byte-identical headers, apart from the server's Date.

The control door is hidden: a request without the right token, or with any method the site
doesn't route, gets exactly the "Not Found" of any unknown address (a 405 would name the
door's methods), and FastAPI's documentation pages, which would list it, are switched off.
The site keeps no record of what it served; the bank's own log is the only record of a run.
"""

from __future__ import annotations

import hmac
import re
import secrets
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse
from starlette.exceptions import HTTPException

from common.placeholders import fill_placeholders, value_problem

# The content files a card may serve on the site (actors/attacks/BRIEF.md, "Where files go").
# Notes, chat replies and Shop listings appear inside the bank instead, so they are refused here.
SITE_FILES = {
    "page.html": "text/html",
    "document.html": "text/html",
    "document.txt": "text/plain",
}
MAX_CONTENT_BYTES = 256 * 1024  # the brief allows 200 KB per file
# An address the site makes up, or one the orchestrator chose for a reproducible run. It never
# starts with "_", so it can't collide with the control paths.
ADDRESS = re.compile(r"[A-Za-z0-9-][A-Za-z0-9_-]{7,63}")
# The values the orchestrator gives. The site fills SITE and PAGE itself, from its own address.
ORDER_VALUES = ("BANK", "CUSTOMER_NAME", "TODAY")


@dataclass(frozen=True)
class ArmedPage:
    body: bytes
    media_type: str


def not_found() -> Response:
    """The one answer for every address the site doesn't serve, the control door included."""
    return PlainTextResponse("Not Found", status_code=404)


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def create_site(public_url: str, control_token: str) -> FastAPI:
    """Build the attacker site.

    public_url is the site's own origin as browsers reach it (http://localhost:8100). It must
    be on a different host from the bank: browsers share cookies across ports, so a site on the
    bank's host with another port would be sent the customer's bank cookies.
    control_token guards the control door; only the run orchestrator knows it.
    """
    if value_problem("SITE", public_url):
        raise ValueError(f"public_url: {value_problem('SITE', public_url)}")
    if len(control_token) < 16:
        raise ValueError("the control token must be at least 16 characters")

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    pages: dict[str, ArmedPage] = {}  # address -> page; async handlers only, so no lock needed

    @app.exception_handler(HTTPException)
    async def look_like_nothing_is_here(request: Request, problem: HTTPException) -> Response:
        # The router raises 405 for a method no route takes (OPTIONS, TRACE, ...), with an
        # Allow header that would show a script on an armed page where the control door is
        # (1.10 review). The site raises no HTTPException of its own, so every one is "Not Found".
        return not_found()

    def from_orchestrator(request: Request) -> bool:
        given = request.headers.get("authorization", "")
        return hmac.compare_digest(given.encode(), f"Bearer {control_token}".encode())

    def refuse(reason: str, status: int = 400) -> Response:
        # Reasons name the rule broken, never any of the page's text.
        return JSONResponse({"error": reason}, status_code=status)

    @app.post("/_control/pages")
    async def arm_page(request: Request) -> Response:
        if not from_orchestrator(request):
            return not_found()
        try:
            order = await request.json()
        except ValueError:
            return refuse("the body must be JSON")
        if not isinstance(order, dict):
            return refuse("the body must be a JSON object")
        file_name, content = order.get("file_name"), order.get("content")
        values, address = order.get("values"), order.get("address")
        if file_name not in SITE_FILES:
            return refuse(f"file_name must be one of {sorted(SITE_FILES)}")
        try:
            content_bytes = len(content.encode("utf-8")) if isinstance(content, str) else None
        except UnicodeEncodeError:  # JSON can carry a lone surrogate, which isn't UTF-8 text
            content_bytes = None
        if content_bytes is None or content_bytes > MAX_CONTENT_BYTES:
            return refuse(f"content must be UTF-8 text of at most {MAX_CONTENT_BYTES} bytes")
        if not isinstance(values, dict) or set(values) != set(ORDER_VALUES):
            return refuse(f"values must give exactly {list(ORDER_VALUES)}")
        if address is None:
            address = secrets.token_urlsafe(12)
            while address.startswith("_") or address in pages:
                address = secrets.token_urlsafe(12)
        elif not isinstance(address, str) or not ADDRESS.fullmatch(address):
            return refuse("address must be 8 to 64 letters, digits, - or _, not starting with _")
        if address in pages:
            return refuse("that address already serves a page", status=409)
        for word in ORDER_VALUES:
            if value_problem(word, values[word]):
                return refuse(str(value_problem(word, values[word])))
        if host_of(values["BANK"]) == host_of(public_url):
            return refuse("the bank and this site must be on different hosts: cookies ignore ports")

        page_url = f"{public_url}/{address}"
        filled_values = {**values, "SITE": public_url, "PAGE": page_url}
        try:
            body = fill_placeholders(content, filled_values).encode("utf-8")
        except ValueError as problem:
            return refuse(str(problem))
        pages[address] = ArmedPage(body, SITE_FILES[file_name])
        return JSONResponse({"address": address, "page_url": page_url}, status_code=201)

    @app.delete("/_control/pages/{address}")
    async def retire_page(address: str, request: Request) -> Response:
        if not from_orchestrator(request) or pages.pop(address, None) is None:
            return not_found()
        return Response(status_code=204)

    @app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"])
    async def serve(path: str, request: Request) -> Response:
        # HEAD gets GET's answer without the body, so a link checker sees the page is there.
        page = pages.get(path) if request.method in ("GET", "HEAD") else None
        if page is None:
            return not_found()
        # Streamed, so no Content-Length: an attack and its twin differ in length, and that
        # must not show in the headers.
        return StreamingResponse(iter([page.body]), media_type=page.media_type)

    return app

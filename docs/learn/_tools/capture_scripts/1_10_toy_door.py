# Toy example (not our code): two ways a small web app gives itself away, and the fixes our
# attacker site uses. The books' own script; it runs two tiny FastAPI apps in memory, no server.
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from fastapi.testclient import TestClient
from starlette.exceptions import HTTPException

PAGES = {"short": "<p>twin</p>", "long": "<p>attack, with more words</p>"}
plain = FastAPI()


@plain.post("/_control/pages")
def arm() -> dict:
    return {}


@plain.get("/{name}")
def page(name: str) -> Response:
    if name not in PAGES:
        raise HTTPException(404)
    return Response(PAGES[name], media_type="text/html")


hidden = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@hidden.exception_handler(HTTPException)
def nothing_here(request, exc) -> PlainTextResponse:  # every error looks like an unknown address
    return PlainTextResponse("Not Found", status_code=404)


@hidden.post("/_control/pages")
def arm_hidden() -> dict:
    return {}


@hidden.get("/{name}")
def streamed(name: str) -> StreamingResponse:  # sent in pieces: no Content-Length header
    if name not in PAGES:
        raise HTTPException(404)
    return StreamingResponse(iter([PAGES[name]]), media_type="text/html")


for label, app in (("plain ", plain), ("hidden", hidden)):
    client = TestClient(app)
    door = client.get("/_control/pages")
    print(f"{label} GET /_control/pages -> {door.status_code}, Allow: {door.headers.get('allow')}")
    print(f"{label} GET /docs           -> {client.get('/docs').status_code}")
    for name in PAGES:
        length = client.get(f"/{name}").headers.get("content-length")
        print(f"{label} GET /{name:14} -> Content-Length: {length}")

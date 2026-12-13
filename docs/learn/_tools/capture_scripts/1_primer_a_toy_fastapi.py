# Toy example (not our code): a FastAPI app with one Jinja2 page and one form, called in-process.
# TestClient sends requests straight to the app; uvicorn, the server, isn't needed for that.

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from jinja2 import DictLoader, Environment

pages = Environment(
    loader=DictLoader({"bill.html": "<p>Bill {{ n }}: {{ due }}</p>"}), autoescape=True
)
app = FastAPI()
BILLS = {"123456789": 1840}


@app.get("/bills/{n}", response_class=HTMLResponse)
def bill_page(n: str) -> str:
    return pages.get_template("bill.html").render(n=n, due=BILLS.get(n, "no bill"))


@app.post("/bills/pay")
def pay(consumer_number: str = Form(...)) -> dict:
    return {"paid": consumer_number in BILLS}


client = TestClient(app)
for answer in (
    client.get("/bills/123456789"),
    client.get("/bills/<i>"),
    client.post("/bills/pay", data={"consumer_number": "123456789"}),
    client.post("/bills/pay", data={}),
):
    shown = answer.text if answer.status_code != 422 else answer.json()["detail"][0]["type"]
    print(answer.request.method, answer.request.url.path, "->", answer.status_code, shown)

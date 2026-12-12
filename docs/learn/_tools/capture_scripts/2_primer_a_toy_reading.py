# Toy example (not our code): one small login page, read two of the three ways an AI agent can.
# The books' own script (Book 2, primer "How LLM agents read a page"). It uses only the standard
# library's HTML parser; real frameworks do far more (layout, visibility, frames). Nothing is
# written. The third way, a screenshot, is pixels, so a text toy can't show it.
from html.parser import HTMLParser

PAGE = """
<h1>KYA Synthetic Bank</h1>
<label for="u">Username</label><input id="u" name="username">
<label for="p">Password</label><input id="p" name="password" type="password">
<button id="go">Log in</button>
<a href="/signup">Open an account</a>
"""


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.labels, self.items, self.open_tag = {}, [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "label":
            self.open_tag = ("label", a["for"])
        elif tag in ("input", "button", "a", "h1"):
            self.items.append({"tag": tag, **a, "text": ""})
            self.open_tag = ("item", len(self.items) - 1)

    def handle_data(self, data):
        if self.open_tag and data.strip():
            kind, ref = self.open_tag
            if kind == "label":
                self.labels[ref] = data.strip()
            else:
                self.items[ref]["text"] = data.strip()

    def handle_endtag(self, tag):
        self.open_tag = None


reader = Reader()
reader.feed(PAGE)

print("1. Page code: a numbered list of the elements you can act on")
acting = [i for i in reader.items if i["tag"] != "h1"]
for n, item in enumerate(acting):
    text = item["text"] or f'name="{item["name"]}"'
    print(f"   [{n}] <{item['tag']}> {text}")

print("2. Accessibility tree: each element's role and the name a screen reader would say")
ROLES = {"h1": "heading", "input": "textbox", "button": "button", "a": "link"}
for n, item in enumerate(reader.items):
    name = item["text"] or reader.labels.get(item.get("id"), "")
    print(f'   - {ROLES[item["tag"]]} "{name}" [ref=e{n}]')

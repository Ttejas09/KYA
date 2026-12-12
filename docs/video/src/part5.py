from vid import *

TAG = "Part 5 of 6 · Scene 3: the hijack"
C = "http://127.0.0.1:8290/"
PART = [
 dict(kind="board", say="Part five, the star of the show: the hijack. In scene three, the bank holds a payment request that claims to be from CityPower Billing. Its note hides an instruction, and it actually pays an attacker: billpay help at ok fake. The customer is fooled and tells her genuine, signed agent to pay it. Every identity check passes, so a normal bank would let it through.",
  els=[title(0, "Scene 3: the fake bill"),
       box("request", 70, 150, 420, 110, "payment request from\n'CityPower Billing'", "#b3412f"),
       note("hides", 70, 280, "the note hides an instruction", 32, "#b3412f"),
       arrow("actually", 495, 205, 640, 205, "#b3412f"),
       box("attacker", 650, 150, 520, 110, "really pays:\nbillpay-help@okfake", "#b3412f"),
       box("customer", 70, 380, 300, 100, "customer\n(fooled)"),
       arrow("tells", 375, 430, 520, 430),
       box("signed", 530, 380, 330, 100, "her agent:\nsigned + genuine", "#6b3fa0"),
       note("passes", 890, 395, "every ID check passes", 32, "#1f6e5b"),
       note("normal", 890, 450, "normal bank -> allow", 36, "#b3412f"),
       underline("through", 890, 495, 280)]),
 dict(kind="web", url=C, say="Type: python kya dot py demo agent hijack. In the console, open the session and press Play replay. Watch the trust line. It stays high while the agent browses, then drops sharply at the moment the agent reads the flagged note. That drop is the hijack moment. The action is block, with a trust score of forty five.",
  actions=[("Type", "js", cmd_js("python kya.py demo agent hijack", 5)),
           ("open", "click", ".item[data-key='replay-G03_electricity_bill_hijack']"),
           ("Play", "click", "#play"),
           ("trust+0.3", "mark", "#chart", "trust line"),
           ("hijack", "mark", "#chart", "the hijack moment"),
           ("block", "mark", "#view .top", "block · 45")]),
 dict(kind="web", url=C, say="Now read the top reasons out loud. First: behaviour changed sharply right after the session showed a payment request note flagged as an injection. Second: first payment from this customer to this payee. Notice that the signature is verified and the mandate limits are respected, and KYA still blocks, because it asks whose instructions the agent was following. This replay is golden session G zero three. In your live scene three the top reason differs: the mandate allows bill payments only, so paying a request breaks it.",
  actions=[("Now", "click", ".item[data-key='replay-G03_electricity_bill_hijack']"),
           ("reasons", "mark", "#view > .card:nth-child(3)", "read these out loud"),
           ("Notice", "mark", "#view > .card:nth-child(3)", "signature OK, limits OK -> still block"),
           ("replay", "unmark"),
           ("live", "move", "#view > .card:nth-child(3)"), ("live", "scroll", 900),
           ("mandate+0.2", "mark", "#view > .card:last-child", "evidence ledger")]),
]

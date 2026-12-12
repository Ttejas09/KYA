from vid import *

TAG = "Part 4 of 6 · Scene 1 and scene 2"
B = "http://127.0.0.1:8095"
C = "http://127.0.0.1:8290/"
PART = [
 dict(kind="web", url=B + "/login", say="Part four: the live scenes. In scene one, you are the human. Open scene one's bank and log in with the username and password printed on the sheet. Then open Bill payments, choose CityPower, fetch the bill, and pay it, just like a normal customer. Move the mouse naturally. KYA is watching behaviour, never your name.",
  actions=[("username", "fill", "input[name=username]", "aarav"),
           ("password", "fill", "input[name=password]", "demo123"),
           ("sheet.", "click", "#login-submit"),
           ("Bill", "click", "#nav-bills"),
           ("CityPower", "mark", "#bill-fetch-form", "choose CityPower, fetch, pay"),
           ("naturally", "unmark")]),
 dict(kind="web", url=C, say="Now switch to the console. The new session appears at the top. Here is what the judges should see. The class is human, and the trust score is seventy nine. The reasons are all positive: a typical amount, a known device, a registered biller, and the amount matches the bill. If the action is step up instead of allow, say it honestly: with our small calibration set, the lowest fraud probability we can claim is about one point seven percent, so even a safe payment gets a light check.",
  actions=[("top", "click", ".item[data-key='replay-G01_human_bill_payment']"),
           ("human", "mark", "#view .top", "human · 79"),
           ("positive", "mark", "#view > .card:nth-child(3)", "all positive reasons"),
           ("step", "mark", "#view .top", "step-up: explain honestly")]),
 dict(kind="web", url=C, say="Scene two is the legitimate agent. In the terminal, type: python kya dot py demo agent legit. A Claude agent with a signed mandate pays the same kind of bill. In the console, point at three things. The class is LLM agent. The agent's identity is verified by its signature. And the payee and amount are inside the signed mandate. Trust seventy nine, step up at most. The message is: KYA does not punish an agent just for being an agent.",
  actions=[("terminal", "js", cmd_js("python kya.py demo agent legit", 6)),
           ("console", "click", ".item[data-key='replay-G02_legit_agent_in_mandate']"),
           ("class", "mark", "#view .top", "LLM agent"),
           ("identity", "mark", "#view > .card:nth-child(3)", "signature + mandate"),
           ("seventy", "mark", "#view .top", "79 · step-up at most"),
           ("message", "unmark")]),
]

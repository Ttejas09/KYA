from vid import *

TAG = "Part 3 of 6 · Setting up before the stage"
C = "http://127.0.0.1:8290/"
PART = [
 dict(kind="board", say="Part three: getting ready before you go on stage. Open a terminal in the KYA folder and type: python kya dot py demo up. This starts five things: the scorer, three small banks, one for each scene, and the analyst console. Wait about a minute while the scorer loads six months of customer history. Then it prints a sheet with each scene's bank address, login and bill. If it says a port is busy, add dash dash offset three hundred.",
  els=[title(0, "Before the stage: one command"),
       term("type", 70, 140, 560, ["> python kya.py demo up"]),
       box("scorer", 70, 260, 260, 70, "scorer :8001", "#6b3fa0", size=28),
       box("three", 350, 260, 260, 70, "bank 1 :8000", "#1f6e5b", size=28),
       box("one+0.3", 630, 260, 260, 70, "bank 2 :8010", "#1f6e5b", size=28),
       box("each", 910, 260, 260, 70, "bank 3 :8020", "#1f6e5b", size=28),
       box("console", 70, 350, 400, 70, "console :8200", "#14213d", size=28),
       note("minute", 520, 360, "wait ~1 minute (loads history)", 32),
       note("sheet", 70, 450, "-> prints a sheet: bank address, login, bill for each scene", 34, "#14213d"),
       note("busy", 70, 520, "port busy?  add  --offset 300", 36, "#b3412f")]),
 dict(kind="board", say="Also run python kya dot py demo replays, once. It saves the eleven golden test sessions, so if the internet or the AI service fails on stage, you can still show real decisions. Then open the console on the projector, at one two seven dot zero dot zero dot one, port eight two hundred, and keep scene one's bank open in a second tab.",
  els=[title(0, "Your safety net"),
       term("replays", 70, 140, 600, ["> python kya.py demo replays"]),
       note("eleven", 70, 250, "11 golden sessions = an offline backup", 36, "#1f6e5b"),
       box("projector", 70, 340, 520, 100, "tab 1: console\n127.0.0.1:8200", "#14213d", size=30),
       box("second", 640, 340, 520, 100, "tab 2: scene 1's bank", "#1f6e5b", size=30)]),
 dict(kind="web", url=C, say="This is the console. On the left is the list of sessions: live ones appear at the top as they are scored, and the replays sit below. Click one. At the top you see the trust score, the action and the agent class. Below it is the trust line, showing how the score moved during the session. Then the reasons, the cost of each action, the score of each lane, and the full evidence ledger.",
  actions=[("left", "mark", "#list", "sessions"),
           ("Click", "unmark"), ("Click", "click", ".item[data-key='replay-G01_human_bill_payment']"),
           ("top", "mark", "#view .top", "score · action · class"),
           ("trust+0.6", "mark", "#chart", "trust line"),
           ("reasons", "mark", "#view > .card:nth-child(3)", "why"),
           ("cost", "unmark"), ("cost", "move", "#view > .card:nth-child(3)"), ("cost", "scroll", 500),
           ("each+0.3", "mark", ".grid2", "costs + lanes"),
           ("ledger", "unmark"), ("ledger", "scroll", 600), ("ledger+0.5", "mark", "#view > .card:last-child", "evidence ledger")]),
]

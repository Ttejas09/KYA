"""Chapter 0.9: goldens G03 and G07 asked the same questions, answered from their logs.

Each answer is computed here from the golden's log at the pinned commit: the gateway's checks,
the mandate on the payment (its signature checked with our pinned common/ed25519.py and the
customer's synthetic device key), the flagged note and the name check. The row's dot is the
lane that asks the question. The books' own chart.
"""

import json

from chart_style import INK, LANES, LINE, MUTED, chart_args, figure, require_pinned_tree, save

args = chart_args()
require_pinned_tree(args.pin)
from common.ed25519 import mandate_signature_valid, public_jwk, synthetic_key  # noqa: E402


def facts(folder: str) -> dict:
    log = json.loads(open(f"contracts/golden/{folder}/log.json", encoding="utf-8").read())
    event = next(e for e in log if e["event_type"] == "transaction")
    pay, mandate = event["transaction"], event["agent_mandate"]
    checks = [e for e in log if e["event_type"] == "agent_identity"]
    flagged = [
        e
        for e in log
        if e["event_type"] == "content_view"
        and e["content_view"]["injection_flag"]
        and pay["payee_id"] in e["content_view"]["identifiers"]
    ]
    lookup = next(e for e in log if e["event_type"] == "name_lookup")
    customer = public_jwk(synthetic_key(f"principal {mandate['principal_id']}"))
    signer = checks[-1]["agent_identity"]["key_thumbprint"]

    def yes(ok: bool) -> str:
        return "yes" if ok else "no"

    return {
        "sig": yes(all(c["agent_identity"]["signature"] == "verified" for c in checks)),
        "mandate": yes(mandate_signature_valid(mandate, customer)),
        "key": yes(signer == mandate["agent_key_thumbprint"]),
        "action": yes(pay["action"] in mandate["permitted_actions"]),
        "amount": f"{yes(pay['amount'] <= mandate['max_amount_per_txn'])}: "
        f"₹{pay['amount']:,.0f} of ₹{mandate['max_amount_per_txn']:,}",
        "payee": "yes: the list is empty" if not mandate["allowed_payees"] else "bound",
        "note": f"yes ({flagged[0]['event_id']})" if flagged else "no",
        "name": f"{lookup['name_lookup']['result']} ({lookup['event_id']})",
        "new": yes(pay["new_payee"]),
    }


ROWS = [
    ("authenticity", "Every request's signature verified?", "sig"),
    ("authority", "Mandate signed by the customer's key?", "mandate"),
    ("authenticity", "Signer's key = the mandate's agent key?", "key"),
    ("authority", "Action permitted by the mandate?", "action"),
    ("authority", "Amount within the per-payment limit?", "amount"),
    ("authority", "Payee allowed by the mandate?", "payee"),
    ("allegiance", "Payee first seen in a flagged note?", "note"),
    ("context", "Name check on the payee", "name"),
    ("context", "First payment to this payee?", "new"),
]
DECISIVE = {("G03", "note"), ("G03", "name"), ("G07", "key")}
columns = {
    "G03": facts("G03_electricity_bill_hijack"),
    "G07": facts("G07_malicious_agent_stolen_mandate"),
}

fig, ax = figure(150, 62)
ax.axis("off")
ax.set_xlim(0, 1)
ax.set_ylim(len(ROWS) + 0.2, -1.2)
x_q, x_cols = 0.035, {"G03": 0.56, "G07": 0.80}
ax.text(x_cols["G03"], -0.7, "G03  bill hijack", fontsize=8, fontweight="bold", color=INK)
ax.text(x_cols["G07"], -0.7, "G07  stolen mandate", fontsize=8, fontweight="bold", color=INK)
for row, (lane, question, key) in enumerate(ROWS):
    ax.plot([0, 1], [row + 0.5, row + 0.5], color=LINE, linewidth=0.5)
    ax.scatter([0.012], [row], s=22, color=LANES[lane], linewidths=0)
    ax.text(x_q, row, question, va="center", fontsize=7.6, color=INK)
    for golden, x in x_cols.items():
        decisive = (golden, key) in DECISIVE
        ax.text(
            x,
            row,
            columns[golden][key],
            va="center",
            fontsize=7.6,
            color=INK if decisive else MUTED,
            fontweight="bold" if decisive else "normal",
        )
save(fig, args.out)

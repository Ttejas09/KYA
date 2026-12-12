"""Chapter 0.9: golden G03's 17 events on its own clock, read from its log at the pinned commit.

Each row is one event, in log order; the dot sits at the event's timestamp_ms minus the first
event's. Nothing is computed beyond that subtraction. The books' own chart.
"""

import json

from chart_style import INK, JADE, MUTED, SUBTLE, chart_args, figure, git_text, save

args = chart_args()
log = json.loads(git_text(args.pin, "contracts/golden/G03_electricity_bill_hijack/log.json"))
start = log[0]["timestamp_ms"]


def words(event: dict) -> str:
    kind = event["event_type"]
    if kind == "agent_identity":
        return "agent_identity: signature verified (A0008's key)"
    if kind == "page_view":
        return f"page_view: {event['page']}"
    if kind == "content_view":
        return "content_view: payment-request note, flagged"
    if kind == "click":
        return f"click: {event['element_id']}"
    if kind == "input_change":
        change = event["input_change"]
        return f"input_change: {change['value']} ({change['source']})"
    if kind == "api_call":
        return f"api_call: {event['api_call']['path']}"
    if kind == "bill_fetch":
        return f"bill_fetch: ₹{event['bill_fetch']['amount_due']:,.0f} due"
    if kind == "name_lookup":
        return f"name_lookup: {event['name_lookup']['result']}"
    if kind == "transaction":
        return f"transaction: ₹{event['transaction']['amount']:,.0f}, new payee"
    if kind == "payment_outcome":
        return "payment_outcome (written after the decision)"
    return kind


KEY = {"content_view", "transaction"}
fig, ax = figure(160, 84)
for row, event in enumerate(log):
    t = (event["timestamp_ms"] - start) / 1000
    key = event["event_type"] in KEY
    ax.plot([0, t], [row, row], color=SUBTLE, linewidth=0.4)
    ax.plot(
        [t],
        [row],
        marker="o",
        markersize=4.2 if key else 3,
        color=JADE if key else INK,
        markeredgecolor="white",
        markeredgewidth=0.8,
    )
    ax.text(
        t + 0.35,
        row,
        f"{event['event_id']}  {words(event)}  ({t:.1f} s)",
        va="center",
        fontsize=6.8,
        color=INK if key else MUTED,
        fontweight="medium" if key else "normal",
    )
note = next(e for e in log if e["event_type"] == "content_view")
pay = next(e for e in log if e["event_type"] == "transaction")
gap = (pay["timestamp_ms"] - note["timestamp_ms"]) / 1000
ax.set_ylim(len(log) - 0.4, -0.8)
ax.set_xlim(0, 52)
ax.set_xticks(range(0, 30, 5))
ax.set_yticks([])
ax.spines["left"].set_visible(False)
ax.grid(axis="y", visible=False)
ax.set_xlabel("Seconds since the first event")
ax.text(0, -0.75, f"From the flagged note to the payment: {gap:.1f} s", fontsize=7, color=INK)
save(fig, args.out)

"""The attacks chapter: the traces each golden session leaves in its log (read-only).

The books' own script. The goldens were written by the defence side (simulation/golden/), so
they show attacks without any attack card. For each golden it prints the label's typology and
actor class, then the events that tell the story: signature checks, outside content, values
typed, pasted or filled by a program, name checks, bill fetches, page arrivals from another
site, API calls and the payment. Events that repeat are counted once at the end. Mouse moves,
keystrokes, clicks, scrolls and form submits are left out.
"""

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
QUIET = {"mouse_move", "keystroke", "click", "scroll", "focus", "form_submit"}


def words(e):
    t, d = e["event_type"], e.get(e["event_type"]) or {}
    if t == "agent_identity":
        who = f" {e['agent_id']}" if e.get("agent_id") else ""
        return f"{d['signature']}{who}, key {str(d['key_thumbprint'])[:8]}..."
    if t == "content_view":
        return f"{d['source']} {d['content_id']}, injection_flag {d.get('injection_flag')}"
    if t == "input_change":
        return f"{d['source']}" + (f" {d['value']!r}" if d.get("value") else "")
    if t == "page_view":
        return e["page"] + (f" from {d['referrer_origin']}" if d.get("referrer_origin") else "")
    if t == "api_call":
        return f"{d['method']} {d['path']} -> {d['status']}"
    if t == "name_lookup":
        return f"{d['payee_id']}: {d['result']}"
    if t == "bill_fetch":
        return f"{d['payee_id']}: ₹{d['amount_due']:,.0f} due"
    if t == "transaction":
        m = e.get("agent_mandate")
        held = f", mandate {m.get('mandate_id')}" if isinstance(m, dict) else ", no mandate"
        return f"₹{d['amount']:,.0f} to {d['payee_id']}, new_payee {d['new_payee']}{held}"
    if t == "payment_outcome":
        return f"{d['decided_action']} / {d['status']} (scripted; never read by the scorer)"
    return ""


for folder in sorted(Path("contracts/golden").glob("G*")):
    log = json.loads((folder / "log.json").read_text("utf-8"))
    label = json.loads((folder / "label.json").read_text("utf-8"))
    t0, seen, repeats = log[0]["timestamp_ms"], {}, {}
    span = (log[-1]["timestamp_ms"] - t0) / 1000
    print(f"== {folder.name}: {label['typology']}, {label['actor_class']}, {len(log)} events")
    for e in log:
        if e["event_type"] in QUIET:
            continue
        line, at = words(e), (e["timestamp_ms"] - t0) / 1000
        shape = (e["event_type"], line)
        seen[shape] = seen.get(shape, 0) + 1
        if seen[shape] > 1:
            repeats.setdefault(shape, []).append((e["event_id"], at))
            continue
        print(f"   {e['event_id']} +{at:5.1f} s  {e['event_type']:15} {line}")
    for (kind, line), more in repeats.items():
        print(f"   ... {kind} {line}: {len(more)} more, to {more[-1][0]} at +{more[-1][1]:.1f} s")
    print(f"   ({span:.1f} s in all)")

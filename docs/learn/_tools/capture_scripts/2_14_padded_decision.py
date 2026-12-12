"""Chapter 2.14: how the scorer decides golden G04 padded to 30,000 events (read-only).

The books' own script. It pads G04 as the latency harness does (padded_g04) and scores it on
an empty store, as the harness does: first the events the bank sends (after scorer_input),
then the whole padded log handed straight to the engine. Lane overruns are fixed with
replay_overruns (none, or the actor lane), so the answers don't depend on this machine's speed.
Nothing is timed or written.
"""

import evaluation.latency as latency
from common.state_store import rebuild
from engine import decision_time
from engine.score import score_with_timings

kept_log = {}
real_visit_of = latency.visit_of


def keep_whole_log(name, log):  # the padded log, as padded_g04 builds it, before bounding
    kept_log["log"] = [e for e in log if e["event_type"] != "payment_outcome"]
    return real_visit_of(name, log)


latency.visit_of = keep_whole_log
visit = latency.padded_g04(30_000)
print(f"events in the visit {visit.raw_events:,}; sent by the bank {len(visit.events):,}")


def show(label, events, overruns):
    view = rebuild([], None).view(decision_time(events))
    decision, _, _ = score_with_timings(events, view, replay_overruns=overruns)
    d = decision["details"]
    windowed = [i for i in d["evidence"] if i["code"] == "LOG_WINDOWED"]
    print(f"{label} ({len(events):,} events), lanes over budget: {overruns or 'none'}")
    print(f"  action {decision['action']}, rule floor {d['hard_floor']}, degraded {d['degraded']}")
    print(f"  LOG_WINDOWED in the ledger: {'yes' if windowed else 'no'}")


show("what the bank sends", visit.events, [])
show("what the bank sends", visit.events, ["actor"])
show("the whole log, straight to the engine", kept_log["log"], [])

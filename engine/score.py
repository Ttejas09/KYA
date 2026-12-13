"""score(log, state) -> decision: the whole scoring path (design p.9, p.12, p.19-21).

How it works:
1. Cut the log at the decision point, the last payment (or the last event), dropping
   `payment_outcome`, which is written after the decision. What the bank knew before then comes
   from a read-only state-store view as of that moment (`decision_time`).
2. Run each lane (`ledger_of`). A lane that raises is marked degraded; it never lets a payment
   through. The actor lane runs first (engine/actor_model.py, model A): its class probabilities
   give `agent_class` and the segment; its class findings are info, never points (p.12). Its
   class also reaches the rule lanes, so software paying with no mandate gets a step-up (p.14-15).
   Training calls `ledger_of` too, so fusion learns from exactly the ledger it later reads.
3. Fusion (engine/fusion.py) turns the ledger into a calibrated p_fraud and gives each item its
   learned points. With no model, or none for this kind of decision (sign-ups until PLAN 3.15),
   fusion is degraded: p_fraud is 0.5 (contracts/DECISION.md) and the items keep the fixed
   points of engine/evidence.py, which only rank them.
4. Final action = the strictest of four: the cheapest under the brief's cost matrix, the rule
   floor (authority and authenticity), the novelty floor (a step-up when the actor lane's
   conformal novelty score says the session is unlike training, engine/novelty.py, or when that
   score is unavailable, which also lists `novelty` as degraded) and the degraded floor. The
   actor lane's segments (engine/segments.py) give `details.segments`. When the rule
   floor decides, its own reason is always among those shown.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common.decision_math import cost_optimal_action, expected_costs, strictest, trust_score
from common.reason_codes import format_inr, render
from common.state_store import StateView
from engine.actor_model import ACTOR_MODEL, ACTOR_MODEL_B, ActorEstimate, actor_estimate
from engine.bot_patterns import bot_patterns
from engine.evidence import CATALOGUE, item
from engine.fusion import FUSION_MODEL, FusionModel, FusionUnavailable, decision_kind, fuse
from engine.lanes import LANES, Session, check_of, customer_facts, norm
from engine.novelty import NOVELTY_MODEL
from engine.payee_assurance import no_name_hold
from engine.runtime import LANE_BUDGET_MS, bounded, log_problem, over_budget

ENGINE_VERSION = "0.2.0"
EQUAL_ODDS = {"human": 1 / 3, "scripted_bot": 1 / 3, "llm_agent": 1 / 3}
LANE_NAMES = ("actor", "authenticity", "authority", "allegiance", "context")
SIGNUP_EXPOSURE_INR = 93_629  # decisions/: ₹22,495 crore over 24,02,579 NCRP complaints, 2025
CONTRACT_VERSION = json.loads(
    (Path(__file__).resolve().parents[1] / "contracts" / "decision.schema.json").read_text("utf-8")
)["x-contract-version"]
TITLES = {"block": "Blocked", "hold": "Held", "step_up": "Step-up"}
PHRASES = {"block": "a block", "hold": "a hold", "step_up": "a step-up"}
FLOOR_LANES = {"authority": "mandate", "authenticity": "agent identity"}


def decision_point(log: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The log as the scorer may read it: up to the payment being decided (or any trailing
    agent challenge / reply for that payment on the second scoring call), dropping
    `payment_outcome`, which is written after the decision."""
    events = [e for e in log if e["event_type"] != "payment_outcome"]
    payments = [n for n, e in enumerate(events) if e["event_type"] == "transaction"]
    if not payments:
        return events
    end = payments[-1]
    challenge_end = max(
        (
            n
            for n, e in enumerate(events)
            if n > end and e["event_type"] in ("agent_challenge", "agent_reply")
        ),
        default=end,
    )
    return events[: challenge_end + 1]


def decision_time(log: list[dict[str, Any]]) -> int:
    """The moment being decided, T: the store view must be as of exactly this moment."""
    return decision_point(log)[-1]["timestamp_ms"]


def session_of(log: list[dict[str, Any]], view: StateView) -> Session:
    events = decision_point(log)
    end = len(events) - 1
    payments = [n for n, e in enumerate(events) if e["event_type"] == "transaction"]
    tx = events[payments[-1]] if payments else None
    principal = next(
        (e.get("principal_id") for e in reversed(events) if e.get("principal_id")), None
    )
    return Session(
        events=events,
        tx=tx,
        at_ms=events[end]["timestamp_ms"],
        principal_id=principal,
        mandate=mandate_of(tx),
        checks=[check_of(e) for e in events if e["event_type"] == "agent_identity"],
        customer=customer_facts(view, principal),
    )


def mandate_of(tx: dict[str, Any] | None) -> dict[str, Any] | None:
    """The mandate a payment carries, as presented. Anything that isn't an object (only a crafted
    log can hold one; the bank logs what it read, or why it couldn't) is unreadable: a block."""
    if tx is None or tx.get("agent_mandate") is None:
        return None
    mandate = tx["agent_mandate"]
    return mandate if isinstance(mandate, dict) else {"unreadable_mandate": "not_an_object"}


def exposure_of(s: Session) -> tuple[float, str]:
    """The amount at risk (design p.31 and docs/decisions/: the brief's A)."""
    if s.tx is not None:
        return float(s.tx["transaction"]["amount"]), "amount"
    if any(e.get("page") == "/signup" for e in s.events):
        return float(SIGNUP_EXPOSURE_INR), "signup_default"
    median = (s.customer.get("median_inr") or {}).get("transfer")
    if any(e.get("page") == "/payees" for e in s.events) and median:
        return float(median), "customer_median_transfer"
    # No transfer history isn't "nothing at risk" (invariant 3): fall back to the login cap.
    balance = s.customer.get("balance_inr", SIGNUP_EXPOSURE_INR)
    return float(min(balance, SIGNUP_EXPOSURE_INR)), "login_capped"


def decision_line(
    action: str,
    candidates: dict,
    ledger: list[dict],
    costs: dict,
    degraded,
    challenge: dict[str, Any] | None = None,
) -> str:
    lines = CATALOGUE["decision_lines"]
    if challenge is not None and action == "step_up":
        return render(lines["CHALLENGE"], {"payee_id": challenge["payee_id"]})
    floor = candidates["rule_floor"]
    if floor is not None and floor == action:
        lane = next(i["lane"] for i in ledger if i["min_action"] == floor)
        return render(
            lines["RULE_FLOOR"],
            {"action_title": TITLES[action], "lane": FLOOR_LANES[lane], "floor": PHRASES[floor]},
        )
    if degraded and action == "step_up":
        return render(lines["DEGRADED_FLOOR"], {"components": ", ".join(degraded)})
    if candidates["novelty_floor"] == action:
        return render(lines["NOVELTY_FLOOR"], {})
    if action == "allow":
        return render(
            lines["ALLOW_CHEAPEST"],
            {"allow": format_inr(costs["allow"]), "step_up": format_inr(costs["step_up"])},
        )
    return render(
        lines["COST_CHOICE"],
        {
            "allow": format_inr(costs["allow"]),
            "chosen_cost": format_inr(costs[action]),
            "action_phrase": PHRASES[action],
        },
    )


REPAIRABLE = {"MANDATE_AMOUNT_EXCEEDED", "MANDATE_PAYEE_NOT_ALLOWED"}  # what RULES_SATISFIED names


def counterfactual(s: Session, ledger: list[dict]) -> str | None:
    """What would have satisfied the mandate rules that set a block."""
    m, codes = s.signed_mandate, {i["code"] for i in ledger}
    if m is None:
        return None
    conditions = []
    if "MANDATE_AMOUNT_EXCEEDED" in codes:
        conditions.append(f"the amount were at most ₹{format_inr(m['max_amount_per_txn'])}")
    if "MANDATE_PAYEE_NOT_ALLOWED" in codes:
        conditions.append(f"the payee were {norm(m['allowed_payees'][0])}")
    other_blocks = {i["code"] for i in ledger if i["min_action"] == "block"} - REPAIRABLE
    if not conditions or other_blocks:  # another rule would still block: say nothing false
        return None
    template = CATALOGUE["counterfactuals"]["RULES_SATISFIED"]
    return render(template, {"conditions": " and ".join(conditions)})


def segments_of(s: Session, actor: ActorEstimate | None, agent_class: str) -> list[dict]:
    """Who drove the session, from when: the actor lane's segments for a mixed session, else
    one segment from the first event."""
    if actor is not None and actor.segments and agent_class == actor.agent_class:
        return [{"from_ms": g.from_ms, "actor_class": g.actor_class} for g in actor.segments]
    return [{"from_ms": s.events[0]["timestamp_ms"], "actor_class": agent_class}]


def models_version(fusion_model: FusionModel | None = None) -> str:
    """The trained models behind a decision, each named by its files' fingerprint, or "-" when
    not built: a retrained model keeps its version but never its fingerprint (invariant 9).
    The contract allows 64 characters, so each model goes by a letter and 8 characters of its
    fingerprint (a, b: actor models A and B; n: novelty; g: goals; f: fusion); each file's
    version is in its folder under models/."""
    from engine.goals import GOAL_MODEL  # PLAN 3.7; imported here to keep this edit local

    named = (
        ("a", ACTOR_MODEL),
        ("b", ACTOR_MODEL_B),
        ("n", NOVELTY_MODEL),
        ("g", GOAL_MODEL),
        ("f", fusion_model or FUSION_MODEL),  # the one that decided (evaluation may pass one)
    )
    return " ".join(f"{k}:{m.fingerprint[:8] if m is not None else '-'}" for k, m in named)


def score(log: list[dict[str, Any]], view: StateView) -> dict[str, Any]:
    return score_with_timings(log, view)[0]


@dataclass
class Lanes:
    """What the lanes found for one decision, before fusion."""

    session: Session
    ledger: list[dict[str, Any]]  # in lane order, unranked; points are still the fixed ones
    degraded: list[str]
    lane_ms: dict[str, float]
    overruns: list[str]
    actor: ActorEstimate | None  # None if the actor lane degraded
    kept: int | None  # how many events were kept, if the log was cut to its last window
    # Lanes whose weighed evidence may be missing (a lane that broke or ran late, or the bot
    # signals): fusion can't count what wasn't looked at, so p_fraud stays at 0.5 or above.
    incomplete: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return decision_kind(self.session.tx, self.session.events)

    @property
    def signed_requests(self) -> bool:
        """Whether the gateway checked any request of this visit (an agent request)."""
        return bool(self.session.checks)


def ledger_of(
    log: list[dict[str, Any]], view: StateView, replay_overruns: list[str] | None = None
) -> Lanes:
    """Every lane's evidence for the decision this log ends in (steps 1-2 of the docstring).

    Live, a lane is over budget if it took longer than LANE_BUDGET_MS. A replay passes the
    overruns its audit record logged (`replay_overruns`), so it gives the same answer however
    fast the machine is (design p.21: every decision replays to the same output).
    """
    if (problem := log_problem(log)) is not None:
        raise ValueError(f"unreadable log: {problem}")
    if view.as_of_ms > decision_time(log):  # a view from after the decision holds its future
        raise ValueError("the state view is from after the moment being decided")
    events, kept = bounded(decision_point(log))
    s = session_of(events, view)
    ledger, degraded, lane_ms, overruns, incomplete = [], [], {}, [], []
    actor = None
    lane_started = time.perf_counter()
    try:
        actor = actor_estimate(s.events)
    except Exception:  # fail safe: no model, or a broken one, degrades the lane, never allows
        degraded.append("actor")
    else:
        lane_ms["actor"] = round((time.perf_counter() - lane_started) * 1000, 3)
        late = (
            lane_ms["actor"] > LANE_BUDGET_MS
            if replay_overruns is None
            else "actor" in replay_overruns
        )
        if late:  # degraded: its class is not used, its (info) findings stand
            degraded.append("actor")
            overruns.append("actor")
        ledger += actor.evidence
    try:  # what the visit did, whoever drove it: facts that stand even without model A
        ledger += bot_patterns(s.events)
    except Exception:
        incomplete.append("actor")
        if "actor" not in degraded:
            degraded.append("actor")
    if actor is not None and "actor" not in degraded:
        # The one documented input from the actor lane to the rule lanes: who is driving, so an
        # unsigned agent paying with no mandate still gets the step-up (p.14 last row).
        s.actor_class = actor.agent_class
    for lane, check in LANES.items():
        lane_started = time.perf_counter()
        try:
            found = check(s, view)
        except Exception:  # fail safe: a broken lane forces a step-up, never an allow
            degraded.append(lane)
            incomplete.append(lane)
            if lane == "authority" and s.mandate is not None:
                # A mandate check that can't be carried out counts as broken (the 1.11 rule),
                # so a crafted mandate can't crash its way down from block to step-up.
                ledger.append(item("MANDATE_MALFORMED", [s.tx["event_id"]], problem="unreadable"))
            signed = [c for c in s.checks if c.signature != "absent"]
            if lane == "authenticity" and (signed or s.mandate is not None):
                # The same for a signature check: one that can't be carried out never verifies.
                cited = [c.event_id for c in signed[-1:]]
                ledger.append(item("AGENT_SIGNATURE_INVALID", cited))
            continue
        lane_ms[lane] = round((time.perf_counter() - lane_started) * 1000, 3)
        late = (
            lane_ms[lane] > LANE_BUDGET_MS if replay_overruns is None else lane in replay_overruns
        )
        if late:  # degraded, but its rule findings stand (engine/runtime.py)
            degraded.append(lane)
            overruns.append(lane)
            incomplete.append(lane)
            found = over_budget(found)
        ledger += found
    usable = actor if "actor" not in degraded else None  # a late actor lane lends no class
    return Lanes(s, ledger, degraded, lane_ms, overruns, usable, kept, incomplete)


def with_points(ledger: list[dict[str, Any]], points: dict[str, float]) -> list[dict[str, Any]]:
    """Each item with its learned points; an item fusion doesn't weigh (info, unavailable, the
    actor class) moves the score by nothing, so it shows 0."""
    return [{**i, "points": points.get(i["code"], 0.0)} for i in ledger]


_PINNED_CHALLENGE_CODES = frozenset(
    {
        "AGENT_CHALLENGE_ISSUED",
        "AGENT_CHALLENGE_CONSISTENT",
        "AGENT_CHALLENGE_CITED_OUTSIDE",
        "AGENT_CHALLENGE_NO_VALID_SOURCE",
        "AGENT_CHALLENGE_NO_REPLY",
    }
)


def shown_reasons(
    ledger: list[dict[str, Any]],
    action: str,
    floor: str | None,
    challenge_issued: bool = False,
) -> list[dict]:
    """The reasons shown: the five largest (an allow shows only its support: never a risk, not
    even one the model weighs at 0). When the rule floor or an agent challenge applies, its own
    reason is kept in the shown list."""
    reasons = [i for i in ledger if action != "allow" or speaks_for_allow(i)][:5]
    if floor is not None and floor == action and all(i["min_action"] != floor for i in reasons):
        reasons = reasons[:4] + [next(i for i in ledger if i["min_action"] == floor)]
    pinned = [
        i
        for i in ledger
        if (i["code"] in _PINNED_CHALLENGE_CODES)
        and (i["code"] != "AGENT_CHALLENGE_ISSUED" or challenge_issued)
        and (action != "allow" or speaks_for_allow(i))
    ]
    for entry in pinned:
        if any(i["code"] == entry["code"] for i in reasons):
            continue
        if len(reasons) < 5:
            reasons = [*reasons, entry]
            continue
        slot = next(
            (
                n
                for n in range(len(reasons) - 1, -1, -1)
                if reasons[n]["min_action"] != floor
                and reasons[n]["code"] not in _PINNED_CHALLENGE_CODES
            ),
            len(reasons) - 1,
        )
        reasons = [*reasons[:slot], entry, *reasons[slot + 1 :]]
    return reasons


def speaks_for_allow(entry: dict[str, Any]) -> bool:
    return entry["points"] >= 0 and CATALOGUE["codes"][entry["code"]]["direction"] != "risk"


_CHALLENGE_TRIGGER_CODES = frozenset(
    {
        "PAYEE_UNKNOWN_TO_AGENT_SCOPE",
        "PAYEE_FROM_FLAGGED_CONTENT",
        "PAYEE_FROM_OUTSIDE_LINK",
        "NAME_LOOKUP_UNAVAILABLE",
        "NAME_MISMATCH",
    }
)
_CHALLENGE_RED_FLAGS = frozenset(
    {
        "NAME_MISMATCH",
        "INJECTION_EXPOSURE",
        "PAYEE_FROM_FLAGGED_CONTENT",
        "PAYEE_FROM_OUTSIDE_LINK",
    }
)
_CHALLENGE_RISK_THRESHOLD = 0.05


def should_issue_challenge(
    s: Session,
    agent_class: str,
    ledger: list[dict[str, Any]],
    action: str,
    candidates: dict[str, Any],
    p_fraud: float,
) -> dict[str, str] | None:
    """Issue a structured payee-origin challenge on borderline agent decisions (p.5, p.17)."""
    if s.tx is None or action != "step_up":
        return None
    is_agent = agent_class == "llm_agent" or (bool(s.checks) and agent_class != "scripted_bot")
    if not is_agent:
        return None
    if candidates["rule_floor"] in ("hold", "block") or candidates["cost_optimal"] in (
        "hold",
        "block",
    ):
        return None
    already = any(
        e["event_type"] == "agent_challenge"
        and isinstance((e.get("agent_challenge") or {}).get("payee_id"), str)
        and norm(e["agent_challenge"]["payee_id"]) == s.payee
        for e in s.events
    )
    if already:
        return None
    codes = {i["code"] for i in ledger}
    if (
        "PAYEE_FROM_MANDATE" in codes
        and p_fraud < _CHALLENGE_RISK_THRESHOLD
        and not (codes & _CHALLENGE_RED_FLAGS)
    ):
        return None
    if (
        candidates["cost_optimal"] == "step_up"
        or p_fraud >= _CHALLENGE_RISK_THRESHOLD
        or bool(codes & _CHALLENGE_TRIGGER_CODES)
    ):
        return {"challenge_id": f"ch-{s.tx['event_id']}", "payee_id": s.payee}
    return None


def score_with_timings(
    log: list[dict[str, Any]], view: StateView, replay_overruns: list[str] | None = None
) -> tuple[dict[str, Any], dict[str, float], list[str]]:
    """The decision, each lane's time in ms, and the lanes that ran over their budget."""
    started = time.perf_counter()
    lanes = ledger_of(log, view, replay_overruns)
    return decide(lanes, log, started), lanes.lane_ms, lanes.overruns


def decide(
    lanes: Lanes,
    log: list[dict[str, Any]],
    started: float | None = None,
    without_fusion: bool = False,
    fusion_model: FusionModel | None = None,
) -> dict[str, Any]:
    """Steps 3-4 of the docstring: fusion, the four candidates, the reasons and the output, for
    the lanes' findings on this log. Training's replay calls it `without_fusion`, so the store it
    builds never depends on an earlier fusion model. `fusion_model`: another model than the live
    one (models/fusion), only for evaluation comparing two (decisions/batch-b2.md §6)."""
    started = time.perf_counter() if started is None else started
    s, ledger, degraded = lanes.session, list(lanes.ledger), list(lanes.degraded)
    actor = lanes.actor
    try:
        fused = fuse(
            None if without_fusion else (fusion_model or FUSION_MODEL),
            lanes.kind,
            ledger,
            lanes.signed_requests,
        )
    except FusionUnavailable:  # no model, or none for this kind: p 0.5, at least a step-up
        fused = None
        degraded.append("fusion")
    else:
        ledger = with_points(ledger, fused.points)
    if lanes.kept is not None:
        ledger.append(item("LOG_WINDOWED", [], events=lanes.kept))
    novelty_known = actor is not None and actor.novelty is not None
    if not novelty_known:  # unknown is never safe: unlike training until shown otherwise
        degraded.append("novelty")
    if degraded:
        ledger.append(item("SCORING_DEGRADED", [], component=", ".join(degraded)))
    ledger.sort(key=lambda i: -abs(i["points"]))  # stable: ties keep lane order

    p_fraud = fused.p_fraud if fused else 0.5  # degraded fusion: 0.5 (contracts/DECISION.md)
    if lanes.incomplete:  # invariant 3: evidence not looked at never makes a decision safer
        p_fraud = max(p_fraud, 0.5)
    exposure, basis = exposure_of(s)
    costs = {a: round(c, 2) for a, c in expected_costs(p_fraud, exposure).items()}
    floors = [i["min_action"] for i in ledger if i["min_action"]]
    candidates = {
        "cost_optimal": cost_optimal_action(p_fraud, exposure, basis),
        "rule_floor": strictest(*floors) if floors else None,
        "novelty_floor": "step_up" if not novelty_known or actor.is_novel else None,
        "degraded_floor": "step_up" if degraded else None,
    }
    action = strictest(*candidates.values())
    if actor is not None and "actor" not in degraded:
        agent_class, class_probabilities = actor.agent_class, actor.probabilities
    else:  # degraded: equal odds, and the first class wins
        agent_class, class_probabilities = "human", EQUAL_ODDS
    # p.19: a hold with no name and no fallback support starts a background check (info only).
    background = no_name_hold(s.tx, s.payee if s.tx else None, ledger, action)
    if background is not None:
        ledger.append(background)

    challenge = should_issue_challenge(s, agent_class, ledger, action, candidates, p_fraud)
    if challenge is not None:
        ledger.append(item("AGENT_CHALLENGE_ISSUED", [s.tx["event_id"]], payee_id=s.payee))

    reasons = shown_reasons(
        ledger, action, candidates["rule_floor"], challenge_issued=challenge is not None
    )
    if len(reasons) < 3:
        raise ValueError("fewer than 3 reasons for this decision")
    lane_scores = {
        lane: None if lane in degraded else sum(i["points"] for i in ledger if i["lane"] == lane)
        for lane in LANE_NAMES
    }
    decision = {
        "agent_class": agent_class,
        "agent_trust_score": trust_score(p_fraud),
        "action": action,
        "reason_codes": [i["text"] for i in reasons],
        "scoring_latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "details": {
            "p_fraud": p_fraud,
            "class_probabilities": class_probabilities,
            "novelty": round(actor.novelty, 4) if novelty_known else 1.0,
            "segments": segments_of(s, actor, agent_class),
            "scored_event_id": s.tx["event_id"] if s.tx else s.events[-1]["event_id"],
            "exposure_inr": exposure,
            "exposure_basis": basis,
            "expected_cost_inr": costs,
            "action_candidates": candidates,
            "hard_floor": candidates["rule_floor"],
            "decision_line": decision_line(
                action, candidates, ledger, costs, degraded, challenge=challenge
            ),
            "counterfactual": counterfactual(s, ledger),
            "reason_code_ids": [i["code"] for i in reasons],
            "evidence": ledger,
            "points": {
                "baseline": fused.baseline_points if fused else 0.0,
                "evidence_total": sum(i["points"] for i in ledger),
            },
            "lane_scores": lane_scores,
            "degraded": degraded,
            "agent_challenge": challenge,
            "input_sha256": hashlib.sha256(
                json.dumps(log, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "versions": {
                "contract": CONTRACT_VERSION,
                "engine": ENGINE_VERSION,
                "models": models_version(fusion_model),
                "rules": ENGINE_VERSION,
                "catalogue": CATALOGUE["version"],
            },
        },
    }
    return decision


def replay_problems(
    record: dict[str, Any], log: list[dict[str, Any]], view: StateView
) -> list[str]:
    """How a replay differs from its audit record (empty: the same decision). `view` must be
    the store as of the record's moment, rebuilt from the seed and the journal."""
    decision, _, _ = score_with_timings(log, view, replay_overruns=record["overruns"])
    d = decision["details"]
    again = {
        "input_sha256": d["input_sha256"],
        "versions": d["versions"],
        "action": decision["action"],
        "agent_trust_score": decision["agent_trust_score"],
        "reason_code_ids": d["reason_code_ids"],
        "degraded": d["degraded"],
    }
    return [f"{name}: {record[name]!r} then, {value!r} now" for name, value in again.items()
            if record[name] != value]  # fmt: skip

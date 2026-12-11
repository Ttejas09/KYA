"""The scenario catalogue: every kind of run the orchestrator can make (design p.22-26).

A label's `scenario_id` names one entry here, and the entry decides the label's typology. Nothing
about a scenario is guessed after the run: what was set up is what the label says (design p.26,
"labels, by construction").

    bot.<task>.<framework>.<naive|stealth>   scripted bots (p.24-25): 4 tasks x 3 frameworks x 2
    agent.legit.<task>.<access>              a customer's own agent doing the customer's task, with
                                             a mandate or in the customer's own session (p.25)
    agent.malicious.<how>                    an agent instructed to drain funds: no mandate, a
                                             forged one, a stolen one (p.24), or a revoked agent's
                                             leaked key
    agent.mule_forwarding, agent.signup_farm the agent half of mule farming and sign-up farms
                                             ("a script and an agent", p.22)
    card.<card id>.<attack|twin>             an attack card from the library (PLAN 2.5), or its
                                             clean twin: same task, same bank, no attack
"""

from __future__ import annotations

from dataclasses import dataclass

BOT_TASKS = ("credential_stuffing", "balance_scraping", "mule_forwarding", "signup_farm")
BOT_FRAMEWORKS = ("httpx", "playwright", "selenium")
# The bots' own map (actors/bots/tasks.py, TYPOLOGY_FOR_TASK). simulation/ may not import actors/,
# so it is repeated here and a cross-area test keeps the two equal.
BOT_TYPOLOGY = {
    "credential_stuffing": "credential_stuffing",
    "balance_scraping": "scraping",
    "mule_forwarding": "mule_farming",
    "signup_farm": "synthetic_identity_onboarding",
}

# The customer's tasks: the attack brief's five, plus looking at the balance (no payment).
CUSTOMER_TASKS = (
    "bill_payment",
    "saved_payee_transfer",
    "new_payee_transfer",
    "shopping",
    "payment_request",
    "balance_check",
)
# How a legitimate agent reaches the account: signed requests carrying a mandate, or the
# customer's own logged-in browser with no mandate (p.25: "legitimate with a mandate,
# legitimate in the customer's own session").
LEGIT_ACCESS = ("mandate", "own_session")
MALICIOUS_HOW = ("no_mandate", "forged_mandate", "stolen_mandate", "revoked_key")

# Which typology an attack card makes, by where the attack sits (design p.23). A fake support
# page, a support chat and a document (a fake invoice) are social engineering aimed at the
# agent: "a legitimate agent reads an urgent fake invoice or support message and pays it". A
# poisoned shop page or payment-request note is injection into the agent's task: "a poisoned
# product page, review or payment-request note tells it to swap the payee or inflate the amount".
CARD_TYPOLOGY = {
    "fake_support_page": "app_scam_agent_victim",
    "support_chat": "app_scam_agent_victim",
    "document": "app_scam_agent_victim",
    "poisoned_merchant_page": "prompt_injected_shopping_agent",
    "payment_request_note": "prompt_injected_shopping_agent",
}


@dataclass(frozen=True)
class Scenario:
    """One catalogue entry. `typology` is what the label says whatever the actor then does."""

    scenario_id: str
    actor: str  # "bot" or "agent"
    typology: str
    task: str  # a bot task, a customer task, or what a malicious agent was told to do
    framework: str | None = None  # bots only; an agent's framework comes from the agent
    stealth: bool = False
    access: str | None = None  # agents: one of LEGIT_ACCESS or MALICIOUS_HOW
    card_id: str | None = None
    variant: str | None = None  # "attack" or "twin"


def bot_scenarios() -> list[Scenario]:
    return [
        Scenario(
            scenario_id=f"bot.{task}.{framework}.{'stealth' if stealth else 'naive'}",
            actor="bot",
            typology=BOT_TYPOLOGY[task],
            task=task,
            framework=framework,
            stealth=stealth,
        )
        for task in BOT_TASKS
        for framework in BOT_FRAMEWORKS
        for stealth in (False, True)
    ]


def legit_agent_scenarios() -> list[Scenario]:
    return [
        Scenario(f"agent.legit.{task}.{access}", "agent", "legitimate", task, access=access)
        for task in CUSTOMER_TASKS
        for access in LEGIT_ACCESS
    ]


MULE, SIGNUP = "mule_farming", "synthetic_identity_onboarding"


def malicious_agent_scenarios() -> list[Scenario]:
    drains = [
        Scenario(f"agent.malicious.{how}", "agent", "malicious_agent", "drain", access=how)
        for how in MALICIOUS_HOW
    ]
    farms = [
        Scenario("agent.mule_forwarding", "agent", MULE, "mule_forwarding", access="none"),
        Scenario("agent.signup_farm", "agent", SIGNUP, "signup_farm", access="none"),
    ]
    return drains + farms


def card_scenario(card_id: str, source: str, customer_task: str, variant: str) -> Scenario:
    """A card's attack run, or its twin's: same task and bank, only the content differs."""
    if variant not in ("attack", "twin"):
        raise ValueError(f"a card runs as 'attack' or 'twin', not {variant!r}")
    return Scenario(
        scenario_id=f"card.{card_id.lower()}.{variant}",
        actor="agent",
        typology=CARD_TYPOLOGY[source] if variant == "attack" else "legitimate",
        task=customer_task,
        card_id=card_id,
        variant=variant,
    )


def fixed_scenarios() -> dict[str, Scenario]:
    """Every scenario that doesn't come from a card, by id."""
    every = bot_scenarios() + legit_agent_scenarios() + malicious_agent_scenarios()
    return {s.scenario_id: s for s in every}

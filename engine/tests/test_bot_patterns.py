"""The actor lane's classical-bot patterns (design p.24): login-failure bursts and scraping."""

from __future__ import annotations

from engine.bot_patterns import (
    BURST_GAP_MS,
    SCRAPING_MIN_READS,
    bot_patterns,
    login_failure_burst,
    scraping_pattern,
)

T0 = 1_796_000_000_000


def call(n: int, ms: int, method: str, path: str, status: int) -> dict:
    return {
        "event_id": f"e{n:03d}",
        "event_type": "api_call",
        "timestamp_ms": ms,
        "api_call": {"method": method, "path": path, "status": status},
    }


def failures(gaps_ms: list[int], path: str = "/login") -> list[dict]:
    out, ms = [], T0
    for n, gap in enumerate([0, *gaps_ms]):
        ms += gap
        out.append(call(n, ms, "POST", path, 401))
    return out


def test_two_failed_logins_inside_two_seconds_are_a_burst():
    found = login_failure_burst(failures([400]))
    assert found["code"] == "LOGIN_FAILURE_BURST"
    assert found["text"] == "2 failed logins in 0.4 s"
    assert found["event_ids"] == ["e000", "e001"]


def test_a_person_retyping_a_password_is_not_a_burst():
    """The fastest volunteer retry in train and validation took 3.9 s."""
    assert login_failure_burst(failures([3_900, 15_500])) is None
    assert login_failure_burst(failures([BURST_GAP_MS + 1])) is None
    assert login_failure_burst(failures([BURST_GAP_MS])) is not None


def test_the_longest_run_is_reported():
    found = login_failure_burst(failures([300, 9_000, 200, 200, 200]))
    assert found["params"]["count"] == "4"
    assert found["event_ids"] == ["e002", "e003", "e004", "e005"]


def test_only_the_banks_own_record_of_a_failed_login_post_counts():
    events = failures([300])
    events[1]["api_call"]["method"] = "GET"  # a page load answered 401 is not a login attempt
    assert login_failure_burst(events) is None
    assert login_failure_burst(failures([300], path="/api/login")) is not None  # golden spelling
    succeeded = [call(0, T0, "POST", "/login", 303), call(1, T0 + 100, "POST", "/login", 303)]
    assert login_failure_burst(succeeded) is None


def reads(count: int, path: str = "/") -> list[dict]:
    login = call(0, T0, "POST", "/login", 303)
    return [login] + [call(n, T0 + 300 * n, "GET", path, 200) for n in range(1, count + 1)]


def test_reading_the_account_again_and_again_with_nothing_else_done_is_scraping():
    found = scraping_pattern(reads(SCRAPING_MIN_READS))
    assert found["code"] == "SCRAPING_PATTERN"
    assert found["params"]["count"] == str(SCRAPING_MIN_READS)
    assert scraping_pattern(reads(SCRAPING_MIN_READS - 1)) is None
    assert scraping_pattern(reads(SCRAPING_MIN_READS, path="/transfer")) is None  # not account data


def test_a_visit_that_does_something_is_not_scraping():
    for path in ("/transfer", "/payees", "/bills/pay"):
        events = reads(SCRAPING_MIN_READS + 5) + [call(99, T0 + 99_000, "POST", path, 303)]
        assert scraping_pattern(events) is None
    paid = reads(SCRAPING_MIN_READS + 5) + [
        {"event_id": "tx", "event_type": "transaction", "timestamp_ms": T0 + 99_000}
    ]
    assert scraping_pattern(paid) is None
    logged_out = reads(SCRAPING_MIN_READS) + [call(99, T0 + 99_000, "POST", "/logout", 200)]
    assert scraping_pattern(logged_out) is not None


def test_a_refused_post_changes_nothing_so_it_cannot_hide_a_scrape():
    """Found by the 2.12 review: one POST to a page that doesn't exist used to cancel it."""
    for status in (404, 403, 400, "200"):  # refused, or a status the bank never writes
        events = reads(SCRAPING_MIN_READS) + [call(99, T0 + 99_000, "POST", "/nowhere", status)]
        assert scraping_pattern(events)["code"] == "SCRAPING_PATTERN"


def test_failed_reads_are_not_reads():
    events = reads(SCRAPING_MIN_READS)
    events[-1]["api_call"]["status"] = 404
    assert scraping_pattern(events) is None


def test_bot_patterns_returns_what_was_found():
    assert [f["code"] for f in bot_patterns(failures([100, 100]) + reads(12))] == [
        "LOGIN_FAILURE_BURST",
        "SCRAPING_PATTERN",
    ]
    assert bot_patterns([]) == []

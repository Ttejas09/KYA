"""The PaySim provenance report: where the data came from, what it is, how we used it.

The lead asked for one for every dataset we download (2026-12-11). It is built only from the
two committed files, paysim_source.json and paysim_profile.json, so anyone can rebuild it
without the raw data: `python kya.py paysim report` writes docs/datasets/paysim.html, and
printing that page from a browser gives the PDF beside it.

How it's put together:
- four charts drawn with matplotlib as SVG, with text left as text so the page's font is
  used; colours are the validated categorical slots (PAYMENT blue, TRANSFER orange, fraud
  aqua, the same entity keeping the same colour in every chart);
- every chart has a table of its numbers beside it, because two of the colours are light
  on white and a printed page can't be hovered;
- the page is paysim_report_page.html, a template with $name placeholders (so the CSS
  needs no escaping) and a print stylesheet for A4.
"""

from __future__ import annotations

import html
import io
import json
from pathlib import Path
from string import Template
from typing import Any

import matplotlib

matplotlib.use("Agg")  # draw to files only, never open a window
import matplotlib.pyplot as plt  # noqa: E402  (must come after choosing the backend)
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter  # noqa: E402

from simulation.principals.paysim import SOURCE_FILE  # noqa: E402
from simulation.principals.paysim_profile import PROFILE_FILE  # noqa: E402
from simulation.principals.rupees import (  # noqa: E402
    KINDS,
    drawn_mean,
    paysim_percentiles,
    rupee_average,
    scale,
)

ROOT = Path(__file__).resolve().parents[2]
REPORT_FILE = ROOT / "docs" / "datasets" / "paysim.html"

# Validated categorical slots 1-3 (dataviz reference palette, light mode).
COLOURS = {"PAYMENT": "#257de0", "TRANSFER": "#f47230", "fraud": "#00b894"}
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
SHOWN_PERCENTILES = [1, 5, 25, 50, 75, 95, 99]

plt.rcParams.update(
    {
        "svg.fonttype": "none",  # keep text as text in the SVG
        "svg.hashsalt": "kya-paysim",  # same ids on every run, so the file is reproducible
        "font.size": 9,
        "text.color": TEXT,
        "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


def n(value: float) -> str:
    """A number with international digit grouping (PaySim isn't Indian data)."""
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def svg(figure: plt.Figure) -> str:
    buffer = io.StringIO()
    figure.savefig(buffer, format="svg", bbox_inches="tight", metadata={"Date": None})
    plt.close(figure)
    text = buffer.getvalue()
    return text[text.index("<svg") :]  # drop the XML prologue so it can sit inside HTML


def axes(width: float = 6.6, height: float = 2.6) -> tuple[plt.Figure, plt.Axes]:
    figure, ax = plt.subplots(figsize=(width, height))
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    return figure, ax


def plain_amount(value: float, _position: int) -> str:
    """Tick labels as plain grouped numbers (0.01, 100, 10,000), not powers of ten."""
    return f"{value:,.0f}" if value >= 1 else f"{value:g}"


def share_below_chart(lines: dict[str, list[float]], xlabel: str) -> str:
    """Share of rows at or below each amount, on a log scale: one line per kind."""
    figure, ax = axes(height=2.3)
    for name, percentiles in lines.items():
        colour = COLOURS["fraud" if name.startswith("fraud") else name.split()[-1]]
        ax.plot(percentiles, range(101), color=colour, linewidth=1.6, label=name)
    ax.set_xscale("log")
    # A label every two powers of ten and a tick at each one, so the labels never touch.
    ax.xaxis.set_major_locator(LogLocator(base=100))
    ax.xaxis.set_major_formatter(FuncFormatter(plain_amount))
    ax.xaxis.set_minor_locator(LogLocator(base=10, subs=(1.0,)))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xlabel(xlabel)
    ax.set_ylabel("% of rows at or below")
    ax.legend(frameon=False, loc="upper left")  # the empty corner in both charts
    return svg(figure)


def hours_chart(hour_counts: dict[str, list[int]]) -> str:
    figure, ax = axes()
    for kind, counts in hour_counts.items():
        label = "fraud (all types)" if kind == "fraud" else f"legitimate {kind}"
        shares = [100 * c / sum(counts) for c in counts]
        ax.plot(
            range(24),
            shares,
            color=COLOURS[kind],
            linewidth=1.6,
            marker="o",
            markersize=3,
            label=label,
        )
    ax.set_xticks(range(0, 24, 3), [f"{h:02d}:00" for h in range(0, 24, 3)])
    ax.set_xlabel("hour of day, with hour = (step - 1) mod 24")
    ax.set_ylabel("% of the kind's rows")
    ax.legend(frameon=False, loc="upper left")
    return svg(figure)


def senders_buckets(histogram: dict[str, int]) -> list[tuple[str, int]]:
    counts = {int(k): v for k, v in histogram.items()}
    buckets = [(str(k), counts.get(k, 0)) for k in range(1, 11)]
    buckets.append(("11+", sum(v for k, v in counts.items() if k > 10)))
    return buckets


def senders_chart(buckets: list[tuple[str, int]], receivers: int) -> str:
    figure, ax = axes(height=2.3)
    shares = [100 * count / receivers for _, count in buckets]
    ax.bar(
        [label for label, _ in buckets],
        shares,
        color=COLOURS["TRANSFER"],
        width=0.8,
        edgecolor="white",
        linewidth=1.5,
    )  # the white edge is the 2px gap between bars
    ax.grid(axis="x", visible=False)
    ax.set_xlabel("distinct senders")
    ax.set_ylabel("% of receivers")
    return svg(figure)


def table(headers: list[str], rows: list[list[Any]]) -> str:
    head = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def build_report(source: dict[str, Any], profile: dict[str, Any]) -> str:
    """The whole report as one HTML page."""
    rows, amounts, obs = profile["rows"], profile["amounts"], profile["observations"]
    fraud, senders = profile["fraud"], profile["senders_per_transfer_receiver"]
    buckets = senders_buckets(senders["histogram"])
    hours = profile["hour_counts"]
    kind_names = {
        "upi_p2p": "UPI, person to person",
        "upi_p2m": "UPI, person to merchant",
        "imps": "IMPS",
        "neft": "NEFT",
        "bbps": "BBPS bills",
    }
    anchors = table(
        ["Kind", "PaySim shape", "Count (lakh)", "Value (Rs crore)", "Average", "Scale", "Source"],
        [
            [
                kind_names[k.kind],
                k.paysim_type,
                f"{k.volume_lakh:,.2f}",
                f"{k.value_crore:,.0f}",
                f"₹{rupee_average(k.kind):,.0f}",
                f"{scale(k.kind):.6f}",
                html.escape(k.source),
            ]
            for k in KINDS.values()
        ],
    )
    sections = {
        "anchors": anchors,
        "where": table(
            ["", ""],
            [
                ["Dataset", f"Kaggle <code>{source['dataset']}</code>: “{source['title']}”"],
                ["Creator", source["creator"]],
                ["Licence", f"{source['licence']} (checked again by the fetch; PLAN 0.11)"],
                [
                    "Version",
                    f"{source['kaggle_version']}, last updated "
                    f"{source['kaggle_last_updated'][:10]}",
                ],
                ["Dataset page", f"<code>{source['dataset_page']}</code>"],
                ["Metadata read from", f"<code>{source['metadata_url']}</code>"],
                [
                    "Downloaded from",
                    f"<code>{source['download_url']}</code> (no account "
                    "needed: Kaggle redirects to its own storage)",
                ],
                ["Fetched", source["fetched_at"]],
                [
                    "Zip",
                    f"{source['zip']['name']}: {n(source['zip']['bytes'])} bytes<br>"
                    f"SHA-256 <code>{source['zip']['sha256']}</code>",
                ],
                [
                    "CSV inside",
                    f"{source['csv']['name']}: {n(source['csv']['bytes'])} bytes "
                    f"(Kaggle lists {n(source['kaggle_total_bytes'])})<br>"
                    f"SHA-256 <code>{source['csv']['sha256']}</code>",
                ],
                [
                    "Kept at",
                    "<code>data/external/paysim/</code>, git-ignored: the raw file is "
                    "never committed (licences.md)",
                ],
                ["Citation", html.escape(source["citation"])],
            ],
        ),
        "types": table(
            ["Type", "Rows", "Fraud rows", "What it is in PaySim", "Used by KYA"],
            [
                [t, n(c), n(rows["fraud_by_type"].get(t, 0)), what, used]
                for t, c in rows["by_type"].items()
                for what, used in [TYPE_NOTES[t]]
            ],
        ),
        "amounts_chart": share_below_chart(
            {f"legitimate {k}": amounts[k]["percentiles"] for k in ("PAYMENT", "TRANSFER")},
            "amount, PaySim local currency (log scale)",
        ),
        "amounts_table": table(
            ["Legitimate", "Rows", "Mean", *[f"p{p}" for p in SHOWN_PERCENTILES]],
            [
                [
                    k,
                    n(a["count"]),
                    n(a["mean"]),
                    *[n(a["percentiles"][p]) for p in SHOWN_PERCENTILES],
                ]
                for k, a in amounts.items()
            ],
        ),
        "hours_chart": hours_chart(hours),
        "hours_table": table(
            ["Hour", *[f"{h:02d}" for h in range(24)]],
            [[k, *[f"{100 * c / sum(v):.1f}" for c in v]] for k, v in hours.items()],
        ),
        "senders_chart": senders_chart(buckets, senders["receivers"]),
        "senders_table": table(
            ["Distinct senders", *[label for label, _ in buckets]],
            [["Receivers", *[n(count) for _, count in buckets]]],
        ),
        "fraud_chart": share_below_chart(
            {
                "legitimate TRANSFER": amounts["TRANSFER"]["percentiles"],
                "fraud TRANSFER": fraud["transfer_amounts"]["percentiles"],
            },
            "transfer amount, PaySim local currency (log scale)",
        ),
        "fraud_table": table(
            [
                "Fraud transfers",
                "Paired with a cash-out",
                "Not paired",
                "Cash-out in the very next row",
                "Gap in hours: count",
            ],
            [
                [
                    n(fraud["cash_out"]["transfers"]),
                    n(fraud["cash_out"]["paired"]),
                    n(fraud["cash_out"]["unmatched"]),
                    n(fraud["cash_out"]["cash_out_in_the_next_row"]),
                    ", ".join(
                        f"{g} h: {n(c)}" for g, c in fraud["cash_out"]["gap_in_steps"].items()
                    ),
                ]
            ],
        ),
    }
    return Template(PAGE).substitute(
        **sections,
        total=n(rows["total"]),
        first_step=rows["steps"][0],
        last_step=rows["steps"][1],
        distinct_senders=n(obs["distinct_senders"]),
        repeat_senders=n(obs["senders_seen_more_than_once"]),
        repeat_share=f"{100 * obs['senders_seen_more_than_once'] / obs['distinct_senders']:.2f}",
        most_rows=obs["most_rows_for_one_sender"],
        busiest_day=n(max(obs["rows_per_day"])),
        quietest_day=n(min(obs["rows_per_day"])),
        days=len(obs["rows_per_day"]),
        merchants=n(obs["merchant_receivers"]),
        single_merchants=n(obs["merchant_receivers_with_one_sender"]),
        ten_million=n(obs["transfers_of_exactly_10_million"]["legitimate"]),
        ten_million_fraud=n(obs["transfers_of_exactly_10_million"]["fraud"]),
        fraud_max=n(profile["fraud"]["transfer_amounts"]["percentiles"][100]),
        legit_max=n(amounts["TRANSFER"]["percentiles"][100]),
        drawn_transfer_mean=n(round(drawn_mean(paysim_percentiles("TRANSFER")), 2)),
        transfer_mean=n(amounts["TRANSFER"]["mean"]),
        receivers=n(senders["receivers"]),
        csv_sha=source["csv"]["sha256"],
        fraud_mean=n(fraud["transfer_amounts"]["mean"]),
        fraud_median=n(fraud["transfer_amounts"]["median"]),
        legit_median=n(amounts["TRANSFER"]["median"]),
        linked=n(fraud["cash_out"]["cash_out_sender_is_transfer_receiver"]),
        paired=n(fraud["cash_out"]["paired"]),
        median_ratio=f"{amounts['TRANSFER']['median'] / amounts['PAYMENT']['median']:.0f}",
    )


TYPE_NOTES = {
    "PAYMENT": ("paying a merchant", "yes: the shape of merchant payments"),
    "TRANSFER": ("sending money to another customer", "yes: the shape of transfers; fraud"),
    "CASH_OUT": ("withdrawing cash through an agent", "only to time fraud cash-outs"),
    "CASH_IN": ("depositing cash through an agent", "no: our bank has no cash"),
    "DEBIT": ("moving money out to a bank account", "no"),
}


def write_report(path: Path = REPORT_FILE) -> Path:
    source = json.loads(SOURCE_FILE.read_text(encoding="utf-8"))
    profile = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_report(source, profile), encoding="utf-8", newline="\n")
    return path


PAGE = (Path(__file__).with_name("paysim_report_page.html")).read_text(encoding="utf-8")

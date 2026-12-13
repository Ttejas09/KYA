"""Book 1, chapter 1.12: when in the day PaySim's rows fall (hour = (step - 1) mod 24).

Counts are simulation/principals/paysim_profile.json (hour_counts.PAYMENT, .TRANSFER, .fraud)
at the pin, drawn as each series' share of its own rows so the three can share one axis.
"""

from chart_style import INK, JADE, MUTED, chart_args, figure, git_json, save

args = chart_args()
counts = git_json(args.pin, "simulation/principals/paysim_profile.json")["hour_counts"]

fig, ax = figure(150, 58)
styles = {
    "TRANSFER": (INK, "-", "legitimate TRANSFER"),
    "PAYMENT": (JADE, "-", "legitimate PAYMENT"),
    "fraud": (MUTED, (0, (3, 2)), "fraud (flat: 1/24 is 4.2%)"),
}
for name, (colour, style, label) in styles.items():
    shares = [100 * c / sum(counts[name]) for c in counts[name]]
    ax.plot(range(24), shares, color=colour, linestyle=style, linewidth=1.3)
    peak = max(range(24), key=shares.__getitem__) if name != "fraud" else 2
    offset = {"TRANSFER": (6, 4), "PAYMENT": (-150, 6), "fraud": (2, 6)}[name]
    ax.annotate(f"{label}", (peak, shares[peak]), xytext=offset, textcoords="offset points",
                fontsize=7.5, color=INK)  # fmt: skip
ax.set_xlim(0, 23)
ax.set_xticks(range(0, 24, 3))
ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
ax.set_ylim(0, 11)
ax.set_xlabel("Hour of the day (PaySim's step 1 taken as 00:00 to 01:00)")
ax.set_ylabel("Share of that kind's rows (%)")
save(fig, args.out)

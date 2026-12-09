"""Build publication-size PNGs from validated BigQuery aggregates."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import PercentFormatter

from .analysis import ROOT, load_run, reconcile

PALETTE = ("#59253A", "#78244C", "#895061", "#0677A1", "#2D4159")


def chart_exports(exports, output):
    reconcile(exports)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    frames = {name: pd.DataFrame(rows) for name, rows in exports.items()}
    written = []

    def save(fig, name):
        target = output / f"{name}.png"
        fig.savefig(target, dpi=160, bbox_inches="tight")
        plt.close(fig)
        written.append(target)

    def figure(title, nrows=1):
        fig, axes = plt.subplots(nrows, 1, figsize=(10, 4 if nrows == 1 else 6), layout="constrained")
        fig.suptitle(title, color=PALETTE[4], fontweight="bold")
        return fig, axes

    def numeric(frame, field):
        return pd.to_numeric(frame[field], errors="coerce")

    activity = frames["activity"]
    fig, ax = figure("Observed active users")
    for metric, color in zip(("dau", "wau", "mau"), PALETTE):
        ax.plot(pd.to_datetime(activity["day"]), numeric(activity, metric), label=metric.upper(), color=color)
    ax.set(xlabel="GA4 property date", ylabel="Distinct users")
    ax.legend()
    save(fig, "activity")

    daily = frames["revenue"].query("grain == 'day'")
    days = pd.to_datetime(daily["day"])
    fig, (ax, ax2) = figure("Observed purchases and covered revenue", 2)
    ax.plot(days, numeric(daily, "orders"), color=PALETTE[0])
    ax2.plot(days, numeric(daily, "revenue_usd"), color=PALETTE[3])
    ax.set_ylabel("Orders")
    ax2.set(xlabel="GA4 property date", ylabel="Gross USD")
    save(fig, "revenue")

    steps = frames["funnel"].query("dimension == 'all'").copy()
    steps["stage_order"] = numeric(steps, "stage_order")
    steps = steps.sort_values("stage_order")
    fig, ax = figure("Sequential session funnel · 30-minute window")
    ax.barh(steps["stage"], numeric(steps, "sessions"), color=PALETTE[0])
    ax.invert_yaxis()
    ax.set_xlabel("Sessions reaching the stage")
    save(fig, "funnel")

    retention = frames["retention"].copy()
    retention["retention"] = numeric(retention, "retention")
    retention["horizon"] = numeric(retention, "horizon")
    # Share a scale that resolves the observed rates across both heatmaps.
    peak = retention["retention"].max()
    scale_max = max(0.01, np.ceil(peak * 100) / 100) if pd.notna(peak) else 1
    for grain in ("day", "week"):
        cohorts = retention.query("grain == @grain")
        matrix = cohorts.pivot(index="cohort", columns="horizon", values="retention")
        fig, ax = plt.subplots(figsize=(8, max(4, len(matrix) * 0.18)), layout="constrained")
        colors = LinearSegmentedColormap.from_list("retention", ["#f0eef1", PALETTE[3], PALETTE[4]])
        colors.set_bad("#d6d6d6")
        raster = ax.imshow(np.ma.masked_invalid(matrix.to_numpy()), vmin=0, vmax=scale_max, aspect="auto", cmap=colors)
        ticks = np.arange(0, len(matrix), max(1, len(matrix) // 24))
        ax.set_yticks(ticks, matrix.index[ticks])
        ax.set_xticks(np.arange(len(matrix.columns)), [f"D{day}" for day in matrix.columns])
        ax.set(title=f"Retention by {grain} cohort · gray = immature", ylabel="First-observed cohort")
        fig.colorbar(raster, ax=ax, label="Returned exactly on day D", format=PercentFormatter(1))
        save(fig, f"retention-{grain}")

    for dimension, title in (("first_user_channel", "First-user source / medium"), ("first_device", "First observed device")):
        group = frames["segments"].query("dimension == @dimension").copy()
        group["users"] = numeric(group, "users")
        group = group.nlargest(10, "users").iloc[::-1]
        labels = group["label"].replace("", "Unknown")
        if dimension == "first_user_channel":
            def channel(label):
                values = json.loads(label)
                return " / ".join(values[key] or "Unknown" for key in ("source", "medium"))

            labels = labels.map(channel)
        fig, ax = figure(f"Purchase conversion by {title.lower()}")
        ax.barh(labels, numeric(group, "purchase_conversion"), color=PALETTE[3])
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.set_xlabel("Buyers / observed users · up to ten largest groups")
        save(fig, dimension)

    if not frames["order_values"].empty:
        values = frames["order_values"]
        fig, ax = figure("Order value distribution")
        ax.hist(numeric(values, "amount_usd"), weights=numeric(values, "orders"), bins=30, color=PALETTE[1])
        ax.set(xlabel="Gross USD per priced order", ylabel="Orders")
        save(fig, "order-values")

    if not frames["buyer_segments"].empty:
        buyers = frames["buyer_segments"].head(12)
        labels = "R" + buyers["r"] + " F" + buyers["f"] + " M" + buyers["m"]
        fig, ax = figure("Largest RFM groups · buyers with complete USD amounts")
        ax.barh(labels, numeric(buyers, "buyers"), color=PALETTE[2])
        ax.invert_yaxis()
        ax.set_xlabel("Buyers")
        save(fig, "buyer-segments")

    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "figures" / "generated")
    args = parser.parse_args()
    for path in chart_exports(load_run(args.exports), args.output):
        print(path)


if __name__ == "__main__":
    main()

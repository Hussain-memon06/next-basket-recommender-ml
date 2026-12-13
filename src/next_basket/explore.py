"""Describe the initial training era only. The final observation window stays closed."""

import logging

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from .data import read_items
from .paths import REPORTS, ROOT, write_json
from .windows import VALID

FIG = ROOT / "reports" / "figures"
INK = "#182F49"
TEAL = "#087E76"
BLUE = "#385DA6"
GOLD = "#B25E1E"


def style():
    FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.titlepad": 12,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.edgecolor": "#C5D3DD",
            "axes.axisbelow": True,
            "ytick.color": INK,
            "xtick.color": INK,
            "text.color": INK,
            "axes.labelcolor": INK,
            "figure.facecolor": "white",
            "font.family": "DejaVu Sans",
        }
    )


def save(fig, name):
    fig.savefig(FIG / name, dpi=155, bbox_inches="tight", pad_inches=0.24)
    plt.close(fig)


def explore():
    style()
    df = read_items(VALID[0])
    df["repeat"] = df.duplicated(["customer", "sku"])
    group = df.groupby(["customer", "event_at"])
    baskets = group.agg(size=("sku", "size"), repeat=("repeat", "mean")).reset_index()
    visits = baskets.groupby("customer").size()
    baskets["prior"] = baskets.groupby("customer").cumcount()
    days = baskets.groupby("customer").event_at.diff().dt.total_seconds().dropna() / 86400
    pop = df.sku.value_counts()
    concentration = pop.cumsum() / len(df)
    active = df.loc[df.event_at >= VALID[0] - pd.Timedelta(days=60), "sku"].nunique()
    months = baskets.event_at.dt.to_period("M")
    monthly = baskets.groupby(months).agg(
        events=("size", "size"), customers=("customer", "nunique"), mean_size=("size", "mean")
    )
    monthly["active_products"] = df.groupby(df.event_at.dt.to_period("M")).sku.nunique()
    monthly.to_csv(REPORTS / "training_months.csv")

    def distribution(x):
        return {
            k: round(float(v), 4)
            for k, v in x.describe(percentiles=[0.25, 0.5, 0.75, 0.9, 0.99]).items()
        }

    history = pd.cut(
        baskets.prior, [-1, 0, 1, 4, 9, np.inf], labels=["First", "1", "2–4", "5–9", "10+"]
    )
    repeat = baskets.groupby(history, observed=True).repeat.agg(["mean", "size"])
    repeat.to_csv(REPORTS / "repeat_by_history.csv")
    write_json(
        REPORTS / "eda.json",
        dict(
            before=str(VALID[0].date()),
            events=len(baskets),
            unique_products=len(pop),
            active_last_60_days=active,
            visits=distribution(visits),
            units_of_variety=distribution(baskets["size"]),
            interval_days=distribution(days),
            share_over_5=float((baskets["size"] > 5).mean()),
            share_top_100=float(concentration.iloc[99]),
            customer_one_event=float((visits == 1).mean()),
            mean_repeat_eligible=float(baskets.loc[baskets.prior >= 2, "repeat"].mean()),
        ),
    )
    fig, axs = plt.subplots(2, 2, figsize=(12, 7.6), layout="constrained")
    fig.suptitle("Purchase patterns   /   December 2009 – January 2011", fontsize=17, weight="bold")
    a, b, c, d = axs.ravel()
    bins = [0, 1, 5, 10, 20, 40, 80, 10000]
    binsizes = pd.cut(
        baskets["size"], bins, labels=["1", "2–5", "6–10", "11–20", "21–40", "41–80", "81+"]
    )
    props = binsizes.value_counts(sort=False, normalize=True)
    a.bar(props.index.astype(str), props, color=TEAL)
    a.set_title("Distinct products per event")
    a.yaxis.set_major_formatter(PercentFormatter(1))
    b.plot(np.arange(1, len(pop) + 1), concentration, color=BLUE, lw=2.5)
    b.set_title("Cumulative share of product appearances")
    b.yaxis.set_major_formatter(PercentFormatter(1))
    b.set_xlabel("Products ranked by purchase events")
    c.bar(repeat.index.astype(str)[1:], repeat["mean"].iloc[1:], color=TEAL)
    c.set_title("Average share of products bought before")
    c.set_xlabel("Previous events observed for this customer")
    c.yaxis.set_major_formatter(PercentFormatter(1))
    d.plot(range(len(monthly)), monthly.events, color=BLUE, lw=2.5, marker="o", ms=4)
    d.set_xticks(range(0, len(monthly), 2), [str(x) for x in monthly.index[::2]], rotation=25)
    d.set_title("Purchase events per calendar month")
    for ax in axs.ravel():
        ax.grid(axis="y", color="#E3EAEF")
        ax.set_ylim(bottom=0)
    save(fig, "purchase_patterns.png")
    logging.info("Training profile complete")


if __name__ == "__main__":
    explore()

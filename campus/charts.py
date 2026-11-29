import tkinter as tk

from .analytics import BANDS, summarize


def bar_chart(parent, title, labels, values, *, unit="人数", limit=None):
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontProperties

    graph = tk.Toplevel(parent)
    graph.title(title)
    graph.geometry("760x480")
    graph.minsize(560, 380)
    figure = Figure(figsize=(7.6, 4.8), dpi=100, layout="constrained", facecolor="#f5f8fa")
    font = FontProperties(family=["Microsoft YaHei", "SimHei", "DejaVu Sans"])
    axes = figure.add_subplot()
    axes.set_axisbelow(True)
    axes.grid(axis="y", color="#dce5ea")
    axes.spines[["top", "right"]].set_visible(False)
    positions = range(len(labels))
    bars = axes.bar(positions, values, color="#177a71", width=0.58)
    axes.set_xticks(positions, labels, fontproperties=font)
    axes.set_xlabel("")
    axes.set_ylabel(unit, fontproperties=font)
    axes.set_title(title, fontproperties=font, pad=13)
    axes.bar_label(bars, fmt="%g", padding=3)
    axes.set_ylim(0, limit if limit is not None else max(1, max(values, default=0) * 1.22))
    canvas = FigureCanvasTkAgg(figure, master=graph)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True)
    return graph


def draw_summary(parent, rows):
    summary = summarize(rows)
    return bar_chart(parent, f"成绩分布（实考 {summary.count} 人次 · 缺考 {summary.absent} 人次）",
                     BANDS, summary.distribution, unit="成绩记录数")

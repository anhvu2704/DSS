"""Biểu đồ kết quả (matplotlib) — lưu PNG vào outputs/<topic>/figures/."""
import os

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

COLORS = {"Baseline": "#9aa5b1", "Đề xuất": "#1d4ed8", "Ablation": "#93c5fd"}


def _save(fig, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    return fig


def metric_bars(table, metrics, path, title=""):
    """Mỗi chỉ số 1 ô; cột = mô hình (màu theo nhóm), thanh lỗi = độ lệch giữa các seed."""
    t = table.copy()
    n = len(metrics)
    fig, axes = plt.subplots(1, n, figsize=(4.2 * n, 0.42 * len(t) + 1.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, m in zip(axes, metrics):
        err = t[m + "_std"].fillna(0).values if m + "_std" in t else None
        ax.barh(t["Mô hình"], t[m], xerr=err, color=[COLORS.get(g, "#ccc") for g in t["Nhóm"]])
        ax.set_title(m)
        ax.invert_yaxis()
        best = t[m].max()
        ax.axvline(best, ls=":", c="#1d4ed8", lw=1)
        for y, v in enumerate(t[m]):
            ax.text(v, y, f" {v:.3f}", va="center", fontsize=7)
    fig.suptitle(title)
    return _save(fig, path)


def recall_curves(curves, path, highlight=None, title="Recall@K theo K"):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for name, c in curves.items():
        lw = 2.5 if highlight and name == highlight else 1.2
        ax.plot(np.arange(1, len(c) + 1), c, label=name, lw=lw)
    ax.set_xlabel("K"); ax.set_ylabel("Recall@K"); ax.set_title(title); ax.grid(alpha=.3)
    ax.legend(fontsize=7, ncol=2)
    return _save(fig, path)


def training_curves(hists, path, names=None):
    names = names or list(hists)
    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    for n in names:
        h = hists[n][0]
        ep = [r["epoch"] for r in h]
        ax[0].plot(ep, [r["loss"] for r in h], label=n)
        ax[1].plot(ep, [r.get("val_recall", np.nan) for r in h], label=n)
    vk = hists[names[0]][0][0].get("val_k", 20)
    ax[0].set_title("BPR loss (train)"); ax[1].set_title(f"Recall@{vk} trên VAL"); ax[0].set_xlabel("epoch")
    ax[1].set_xlabel("epoch")
    for a in ax:
        a.grid(alpha=.3)
    ax[1].legend(fontsize=7)
    return _save(fig, path)


def params_vs_perf(table, metric, path):
    t = table[table["params"] > 0]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for _, r in t.iterrows():
        ax.scatter(r["params"] / 1e6, r[metric], s=60, color=COLORS.get(r["Nhóm"], "#ccc"))
        ax.annotate(r["Mô hình"][:28], (r["params"] / 1e6, r[metric]), fontsize=7, xytext=(4, 2),
                    textcoords="offset points")
    ax.set_xlabel("Tổng tham số (triệu)"); ax.set_ylabel(metric); ax.set_title(f"Số tham số vs {metric}")
    ax.grid(alpha=.3)
    return _save(fig, path)


def ablation_delta(table, proposed, metric, path):
    """Mức GIẢM so với mô hình đầy đủ khi tắt từng thành phần."""
    full = float(table.loc[table["Mô hình"] == proposed, metric].iloc[0])
    a = table[table["Nhóm"] == "Ablation"].copy()
    a["Δ"] = a[metric] - full
    a["thành phần"] = a["Mô hình"].str.replace(proposed, "", regex=False).str.strip()
    a = a.sort_values("Δ")
    fig, ax = plt.subplots(figsize=(7, 0.5 * len(a) + 1.5))
    ax.barh(a["thành phần"], a["Δ"], color=np.where(a["Δ"] < 0, "#ef4444", "#22c55e"))
    ax.axvline(0, c="grey", lw=1)
    for y, v in enumerate(a["Δ"]):
        ax.text(v, y, f" {v:+.4f}", va="center", fontsize=8)
    ax.set_title(f"Ablation: thay đổi {metric} khi bỏ từng thành phần (đầy đủ = {full:.4f})")
    return _save(fig, path)

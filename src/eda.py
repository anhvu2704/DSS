"""
EDA + trực quan hoá đồ thị. Mỗi hàm vẽ 1 hình, lưu PNG vào outputs/eda/ và trả về (fig, bảng số liệu).

EDA:   tổng quan · tương tác theo thời gian · phân phối đuôi dài (user, video) · theo kênh · giờ×thứ ·
       độ trễ comment sau khi đăng video (cơ sở cho mô hình thời gian) · user đa kênh · giữ chân user theo tháng ·
       chia train/val/test
ĐỒ THỊ: mạng KOL theo khán giả chung · đồ thị dị thể quanh 1 user (user–video–kênh–user) ·
       mạng reply giữa các user ảnh hưởng nhất · phân phối bậc (log–log)
"""
import os

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

from .paths import out_dir

GENRE_COLORS = {}


def _save(fig, name):
    p = os.path.join(out_dir("eda"), name)
    fig.tight_layout()
    fig.savefig(p, dpi=150, bbox_inches="tight")
    return p


def _gcolor(genres):
    cmap = plt.get_cmap("tab20")
    for g in sorted(set(genres)):
        GENRE_COLORS.setdefault(g, cmap(len(GENRE_COLORS) % 20))
    return [GENRE_COLORS[g] for g in genres]


def overview(inter, videos, channels):
    t = {
        "Kênh (KOL)": channels["channel_id"].nunique(),
        "Video có metadata": len(videos),
        "Video đã crawl comment": inter["video_id"].nunique(),
        "Tổng tương tác (comment + reply)": len(inter),
        "  · comment gốc": int((inter["kind"] == 0).sum()),
        "  · reply": int((inter["kind"] == 1).sum()),
        "User khác nhau": inter["user_id"].nunique(),
        "Từ ngày": str(inter["ts"].min().date()), "Đến ngày": str(inter["ts"].max().date()),
        "Mật độ ma trận user×video": len(inter[["user_id", "video_id"]].drop_duplicates())
                                     / (inter["user_id"].nunique() * inter["video_id"].nunique()),
    }
    return pd.DataFrame({"Chỉ số": list(t), "Giá trị": list(t.values())})


def time_series(inter):
    d = inter[inter["ts"] >= inter["ts"].max() - pd.Timedelta(days=730)]
    s = d.groupby([d["ts"].dt.to_period("W").dt.start_time, "kind"]).size().unstack(fill_value=0)
    s.columns = ["comment" if c == 0 else "reply" for c in s.columns]
    fig, ax = plt.subplots(figsize=(12, 3.8))
    s.plot(ax=ax, lw=1.2)
    ax.set_title("Số tương tác theo tuần (2 năm gần nhất)"); ax.set_xlabel(""); ax.grid(alpha=.3)
    return _save(fig, "01_time_series.png"), s


def long_tail(inter):
    ua = inter.groupby("user_id")["video_id"].nunique()
    vp = inter.groupby("video_id")["user_id"].nunique()
    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    for a, s, title in ((ax[0], ua, "Số video mỗi user tương tác"), (ax[1], vp, "Số user mỗi video")):
        vc = s.value_counts().sort_index()
        a.loglog(vc.index, vc.values, ".", ms=4)
        a.set_title(title + " (log–log)"); a.set_xlabel("số lượng"); a.set_ylabel("tần suất"); a.grid(alpha=.3)
    stats = pd.DataFrame({"user: số video": ua.describe(percentiles=[.5, .9, .99]),
                          "video: số user": vp.describe(percentiles=[.5, .9, .99])})
    return _save(fig, "02_long_tail.png"), stats


def per_channel(inter, channels, top=30):
    g = inter.groupby("channel_id").agg(tuong_tac=("rid", "size"), user=("user_id", "nunique"),
                                         video=("video_id", "nunique")).reset_index()
    g = g.merge(channels[["channel_id", "name", "genre"]], on="channel_id").sort_values("user", ascending=False)
    t = g.head(top)
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.bar(t["name"], t["user"], color=_gcolor(t["genre"]))
    ax.set_title(f"Top {top} kênh theo số user tương tác (màu = thể loại)")
    ax.tick_params(axis="x", rotation=75, labelsize=8)
    handles = [plt.Rectangle((0, 0), 1, 1, color=GENRE_COLORS[gn]) for gn in sorted(set(t["genre"]))]
    ax.legend(handles, sorted(set(t["genre"])), fontsize=7, ncol=3)
    return _save(fig, "03_per_channel.png"), g


def hour_weekday(inter):
    lt = inter["ts"].dt.tz_convert("Asia/Ho_Chi_Minh")
    m = pd.crosstab(lt.dt.dayofweek, lt.dt.hour)
    m.index = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
    fig, ax = plt.subplots(figsize=(12, 3.5))
    im = ax.imshow(m.values, aspect="auto", cmap="Blues")
    ax.set_yticks(range(7), m.index); ax.set_xticks(range(24)); ax.set_xlabel("Giờ (giờ VN)")
    ax.set_title("Tương tác theo thứ × giờ"); plt.colorbar(im, ax=ax)
    return _save(fig, "04_hour_weekday.png"), m


def comment_delay(inter, videos):
    """Comment đến bao lâu sau khi video đăng → dữ liệu mang tính THỜI GIAN mạnh (cơ sở mô hình thời gian)."""
    v = videos.set_index("video_id")["published_at"]
    pub = inter["video_id"].map(v)
    days = ((inter["ts"] - pub).dt.total_seconds() / 86400).dropna().clip(lower=0)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(np.log10(days + 0.01), bins=80, color="#3b82f6")
    ticks = [0.01, 0.1, 1, 7, 30, 365, 3650]
    ax.set_xticks(np.log10(np.array(ticks) + 0.01), ["15'", "2.4h", "1 ngày", "1 tuần", "1 tháng", "1 năm", "10 năm"])
    q = days.quantile([.25, .5, .75, .9])
    ax.set_title(f"Độ trễ comment sau khi video đăng — trung vị {q[.5]:.1f} ngày, 75% trong {q[.75]:.0f} ngày")
    return _save(fig, "05_comment_delay.png"), q.to_frame("ngày")


def cross_channel(inter):
    n = inter.groupby("user_id")["channel_id"].nunique()
    vc = n.value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(vc.index[:20], vc.values[:20], color="#3b82f6"); ax.set_yscale("log")
    ax.set_title("Số kênh khác nhau mỗi user tương tác (cơ sở cho gợi ý KOL & độ trùng khán giả)")
    ax.set_xlabel("số kênh"); ax.set_ylabel("số user (log)")
    return _save(fig, "06_cross_channel.png"), vc.head(20).to_frame("số user")


def retention(inter, months=12):
    d = inter[inter["ts"] >= inter["ts"].max() - pd.Timedelta(days=31 * months)]
    m = d["ts"].dt.to_period("M")
    act = d.assign(m=m)[["user_id", "m"]].drop_duplicates()
    per = sorted(act["m"].unique())
    rows = []
    for a, b in zip(per[:-1], per[1:]):
        ua, ub = set(act[act.m == a].user_id), set(act[act.m == b].user_id)
        rows.append({"tháng": str(a), "user hoạt động": len(ua), "% quay lại tháng sau": len(ua & ub) / max(1, len(ua))})
    r = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(10, 3.5))
    ax.plot(r["tháng"], r["% quay lại tháng sau"] * 100, "o-")
    ax.set_title("Tỉ lệ user quay lại tháng sau (%)"); ax.tick_params(axis="x", rotation=45); ax.grid(alpha=.3)
    return _save(fig, "07_retention.png"), r


def split_chart(data_list):
    fig, ax = plt.subplots(figsize=(8, 3))
    for k, d in enumerate(data_list):
        ax.barh([d.name], [(d.T_ref - pd.Timestamp("2026-01-01", tz="UTC")).days], color="#93c5fd", label="train" if k == 0 else None)
        ax.barh([d.name], [(d.T_test - d.T_ref).days], left=[(d.T_ref - pd.Timestamp("2026-01-01", tz="UTC")).days],
                color="#facc15", label="val" if k == 0 else None)
        ax.barh([d.name], [(d.T_end - d.T_test).days], left=[(d.T_test - pd.Timestamp("2026-01-01", tz="UTC")).days],
                color="#ef4444", label="test" if k == 0 else None)
    ax.set_xlabel("ngày kể từ 01/01/2026 (train bắt đầu từ trước đó)"); ax.legend(); ax.set_title("Chia dữ liệu theo thời gian")
    return _save(fig, "08_split.png"), None


# ─────────────────────────────────────────────────────────────────────
# TRỰC QUAN HOÁ ĐỒ THỊ
# ─────────────────────────────────────────────────────────────────────
def channel_graph(inter, channels, min_jaccard=0.02, html=True):
    """Mạng KOL: nút = kênh (cỡ = số khán giả, màu = thể loại), cạnh = Jaccard khán giả chung."""
    uc = inter[["user_id", "channel_id"]].drop_duplicates()
    sizes = uc.groupby("channel_id").size()
    multi = uc[uc["user_id"].isin(uc.groupby("user_id").size().loc[lambda s: s >= 2].index)]
    pairs = multi.merge(multi, on="user_id")
    pairs = pairs[pairs["channel_id_x"] < pairs["channel_id_y"]].groupby(["channel_id_x", "channel_id_y"]).size()
    pairs = pairs.reset_index(name="shared")
    pairs["jaccard"] = pairs["shared"] / (pairs["channel_id_x"].map(sizes) + pairs["channel_id_y"].map(sizes) - pairs["shared"])
    meta = channels.set_index("channel_id")
    G = nx.Graph()
    for c, n in sizes.items():
        if c in meta.index:
            G.add_node(c, name=meta.loc[c, "name"], genre=meta.loc[c, "genre"], size=int(n))
    for _, r in pairs[pairs["jaccard"] >= min_jaccard].iterrows():
        G.add_edge(r["channel_id_x"], r["channel_id_y"], weight=float(r["jaccard"]))
    G.remove_nodes_from([n for n in list(G) if G.degree(n) == 0])
    pos = nx.spring_layout(G, weight="weight", seed=0, k=0.6)
    fig, ax = plt.subplots(figsize=(13, 10))
    nx.draw_networkx_edges(G, pos, width=[20 * G[u][v]["weight"] for u, v in G.edges], alpha=.25, ax=ax)
    nx.draw_networkx_nodes(G, pos, node_size=[30 + G.nodes[n]["size"] / 400 for n in G],
                           node_color=_gcolor([G.nodes[n]["genre"] for n in G]), alpha=.85, ax=ax)
    big = sorted(G, key=lambda n: -G.nodes[n]["size"])[:40]
    nx.draw_networkx_labels(G, pos, {n: G.nodes[n]["name"][:16] for n in big}, font_size=7, ax=ax)
    handles = [plt.Line2D([], [], marker="o", ls="", color=GENRE_COLORS[g]) for g in sorted(GENRE_COLORS)]
    ax.legend(handles, sorted(GENRE_COLORS), fontsize=8, ncol=4, loc="lower left")
    ax.set_title(f"Mạng KOL theo khán giả chung (Jaccard ≥ {min_jaccard}) — {G.number_of_nodes()} kênh, "
                 f"{G.number_of_edges()} cạnh"); ax.axis("off")
    p = _save(fig, "g1_channel_network.png")
    if html:
        try:
            from pyvis.network import Network
            net = Network(height="750px", width="100%", notebook=False, cdn_resources="in_line")
            for n in G:
                net.add_node(n, label=G.nodes[n]["name"], size=8 + np.sqrt(G.nodes[n]["size"]) / 15,
                             title=f"{G.nodes[n]['name']} · {G.nodes[n]['genre']} · {G.nodes[n]['size']:,} user",
                             color="#%02x%02x%02x" % tuple(int(255 * c) for c in GENRE_COLORS[G.nodes[n]["genre"]][:3]))
            for u, v, w in G.edges(data="weight"):
                net.add_edge(u, v, value=w, title=f"Jaccard {w:.3f}")
            net.write_html(os.path.join(out_dir("eda"), "g1_channel_network.html"))
        except Exception as e:
            print("pyvis bỏ qua:", e)
    nm = channels.set_index("channel_id")["name"]
    pairs = pairs.assign(kênh_A=pairs["channel_id_x"].map(nm), kênh_B=pairs["channel_id_y"].map(nm))
    return p, pairs.sort_values("jaccard", ascending=False)[["kênh_A", "kênh_B", "shared", "jaccard"]]


def hetero_ego(inter, channels, user_id=None, max_videos=12, max_other_users=25, seed=0):
    """Đồ thị DỊ THỂ quanh 1 user: user → video → kênh, + user khác cùng video, + cạnh reply."""
    rng = np.random.default_rng(seed)
    if user_id is None:
        cnt = inter.groupby("user_id")["video_id"].nunique()
        cands = cnt[(cnt >= 8) & (cnt <= 30)].index
        user_id = rng.choice(cands)
    my = inter[inter["user_id"] == user_id]
    vids = my["video_id"].drop_duplicates().head(max_videos)
    G = nx.Graph()
    name = channels.set_index("channel_id")["name"]
    G.add_node(user_id, t="user*")
    for v in vids:
        G.add_node(v, t="video")
        G.add_edge(user_id, v, t="tương tác")
        ch = inter.loc[inter["video_id"] == v, "channel_id"].iloc[0]
        G.add_node(ch, t="kênh", label=name.get(ch, ch)[:14])
        G.add_edge(v, ch, t="thuộc kênh")
    others = inter[inter["video_id"].isin(vids) & (inter["user_id"] != user_id)]
    top = others.groupby("user_id")["video_id"].nunique().sort_values(ascending=False).head(max_other_users).index
    for o in top:
        G.add_node(o, t="user")
        for v in others.loc[others["user_id"] == o, "video_id"].unique():
            G.add_edge(o, v, t="tương tác")
    rep = inter[(inter["kind"] == 1) & inter["user_id"].isin(set(top) | {user_id}) &
                inter["target_user"].isin(set(top) | {user_id})]
    for _, r in rep.iterrows():
        if r["user_id"] != r["target_user"]:
            G.add_edge(r["user_id"], r["target_user"], t="reply")
    col = {"user*": "#ef4444", "user": "#fca5a5", "video": "#60a5fa", "kênh": "#22c55e"}
    pos = nx.spring_layout(G, seed=seed, k=0.5)
    fig, ax = plt.subplots(figsize=(11, 9))
    for t, style in (("tương tác", dict(alpha=.25)), ("thuộc kênh", dict(alpha=.6, width=2)),
                     ("reply", dict(alpha=.8, style="dashed", edge_color="#f97316", width=1.5))):
        nx.draw_networkx_edges(G, pos, [e for e in G.edges if G.edges[e]["t"] == t], ax=ax, **style)
    for t, c in col.items():
        nodes = [n for n in G if G.nodes[n]["t"] == t]
        nx.draw_networkx_nodes(G, pos, nodes, node_color=c, node_size=260 if t in ("user*", "kênh") else 70, ax=ax)
    nx.draw_networkx_labels(G, pos, {n: G.nodes[n]["label"] for n in G if G.nodes[n]["t"] == "kênh"}, font_size=8, ax=ax)
    handles = [plt.Line2D([], [], marker="o", ls="", color=c) for c in col.values()]
    ax.legend(handles, ["user được chọn", "user khác", "video", "kênh"], loc="lower left")
    ax.set_title("Đồ thị dị thể quanh 1 user: user–video (tương tác), video–kênh, user–user (reply, nét đứt cam)")
    ax.axis("off")
    return _save(fig, "g2_hetero_ego.png"), {"user": user_id, "nút": G.number_of_nodes(), "cạnh": G.number_of_edges()}


def reply_network(inter, top=250):
    r = inter[(inter["kind"] == 1) & inter["target_user"].notna() & (inter["user_id"] != inter["target_user"])]
    e = r.groupby(["user_id", "target_user"]).size().reset_index(name="w")
    deg = pd.concat([e.groupby("user_id")["w"].sum(), e.groupby("target_user")["w"].sum()]).groupby(level=0).sum()
    keep = set(deg.sort_values(ascending=False).head(top).index)
    sub = e[e["user_id"].isin(keep) & e["target_user"].isin(keep)]
    G = nx.from_pandas_edgelist(sub, "user_id", "target_user", "w", create_using=nx.DiGraph)
    main_ch = inter[inter["user_id"].isin(keep)].groupby("user_id")["channel_id"].agg(lambda s: s.value_counts().index[0])
    pr = nx.pagerank(G, weight="w")
    pos = nx.spring_layout(G.to_undirected(), seed=0, k=0.3)
    chans = sorted(set(main_ch.reindex(list(G)).fillna("?")))
    cmap = plt.get_cmap("tab20")
    cidx = {c: cmap(i % 20) for i, c in enumerate(chans)}
    fig, ax = plt.subplots(figsize=(11, 9))
    nx.draw_networkx_edges(G, pos, alpha=.15, arrows=False, ax=ax)
    nx.draw_networkx_nodes(G, pos, node_size=[20 + 4e4 * pr[n] for n in G],
                           node_color=[cidx[main_ch.get(n, "?")] for n in G], alpha=.85, ax=ax)
    ax.set_title(f"Mạng reply giữa {G.number_of_nodes()} user tương tác nhiều nhất (cỡ = PageRank, màu = kênh chính)")
    ax.axis("off")
    return _save(fig, "g3_reply_network.png"), pd.Series(pr).sort_values(ascending=False).head(10)


def degree_distributions(data_t1, data_t2):
    fig, ax = plt.subplots(1, 3, figsize=(14, 4))
    for a, arr, title in ((ax[0], np.bincount(data_t1.tr_u), "Bậc user (đồ thị user–video)"),
                          (ax[1], np.bincount(data_t1.tr_i, minlength=data_t1.n_items), "Bậc video"),
                          (ax[2], np.bincount(np.concatenate([data_t1.uu_src, data_t1.uu_dst])) if data_t1.uu_src is not None
                           else np.array([0]), "Bậc user (đồ thị user–user)")):
        vc = pd.Series(arr[arr > 0]).value_counts().sort_index()
        a.loglog(vc.index, vc.values, ".", ms=4); a.set_title(title); a.grid(alpha=.3)
    return _save(fig, "g4_degree_dist.png"), None

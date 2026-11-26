"""
Chuẩn bị dữ liệu hệ gợi ý — dùng chung cho 2 đề tài. CHIA THEO THỜI GIAN (không rò rỉ tương lai):

    |──────── train ────────|── val (val_days) ──|── test (test_days) ──|
                          T_val                T_test                 T_end
  - Mô hình chỉ thấy tương tác trước T_val (đồ thị train).
  - val: chọn epoch / dừng sớm.   test: báo cáo kết quả cuối.
  - Δt (độ mới) của cạnh tính tại T_ref = T_val.
  - CÙNG HORIZON + LÀM MỚI ĐỒ THỊ: mặc định val_days = test_days = fit_days = 30. Lúc test, đồ thị được dựng lại tại
    T_test (gồm cả tương tác giai đoạn val; đặc trưng cạnh, độ nóng, độ mới tính lại tại T_test) = `data.test_view`.
    Trước đây test dùng đồ thị dừng ở T_val → đặc trưng cũ 14–44 ngày, lệch so với lúc dừng sớm theo val (0–14 ngày).

Đề tài 1 (prepare_videos): item = VIDEO. Dương tính = video user tương tác trong cửa sổ val/test mà CHƯA tương tác
  ở train. Video chỉ xuất hiện sau T_val = item "cold-start" (không có cạnh train) → chỉ mô hình có đặc trưng nội dung
  mới gợi ý được.
Đề tài 2 (prepare_channels): item = KÊNH (KOL). Dương tính = kênh MỚI user bắt đầu tương tác (chưa từng ở train)
  → bài toán "khán giả sẽ chảy sang KOL nào".

Đặc trưng item chỉ dùng thông tin TĨNH (thời lượng, thể loại, tiêu đề, thumbnail, ngày đăng). KHÔNG dùng
view/like/comment count vì chúng được đo lúc crawl (sau giai đoạn test) → rò rỉ tương lai.
"""
import glob
import os
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

DAY = 86400.0


@dataclass
class Graph:
    """Một ảnh chụp đồ thị tại thời điểm T_ref (chỉ dùng tương tác TRƯỚC T_ref)."""
    tr_u: np.ndarray
    tr_i: np.ndarray
    edge_feat: np.ndarray
    warm_items: np.ndarray
    item_dyn: np.ndarray
    uu_src: np.ndarray = None
    uu_dst: np.ndarray = None
    uu_w: np.ndarray = None
    T_ref: pd.Timestamp = None


@dataclass
class RecData:
    name: str
    n_users: int
    n_items: int
    user_ids: np.ndarray                  # index → user_id gốc
    item_ids: np.ndarray                  # index → video_id / channel_id gốc
    # cạnh train (u, i) đã gộp, kèm đặc trưng cạnh động
    tr_u: np.ndarray
    tr_i: np.ndarray
    edge_feat: np.ndarray                 # (E, F) float32
    edge_feat_names: list
    # đánh giá
    val_users: np.ndarray
    val_pos: list                         # list array item index
    test_users: np.ndarray
    test_pos: list
    warm_items: np.ndarray                # bool (n_items,) — có cạnh train
    T_ref: pd.Timestamp = None
    T_test: pd.Timestamp = None
    T_end: pd.Timestamp = None
    uu_src: np.ndarray = None             # cạnh user–user (reply/@mention) trong train
    uu_dst: np.ndarray = None
    uu_w: np.ndarray = None
    item_group: np.ndarray = None         # đề tài 1: kênh của mỗi video
    n_groups: int = 0
    item_feat: np.ndarray = None          # đặc trưng nội dung item (đã chuẩn hoá)
    item_dyn: np.ndarray = None           # đặc trưng ĐỘNG của item tính từ train (độ "nóng" gần đây)
    item_meta: pd.DataFrame = None
    extra: dict = field(default_factory=dict)
    # HUẤN LUYỆN DỰ ĐOÁN CỬA SỔ KẾ TIẾP: đồ thị cắt ở T_fit = T_ref − fit_days, mẫu dương = cặp MỚI trong [T_fit, T_ref)
    fit: Graph = None
    fit_pos_u: np.ndarray = None
    fit_pos_i: np.ndarray = None
    test_view: "RecData" = None            # bản với đồ thị làm mới tại T_test (dùng khi chấm test)

    def full_graph(self):
        """Đồ thị đầy đủ (trước T_ref) — dùng khi đánh giá val/test."""
        return Graph(self.tr_u, self.tr_i, self.edge_feat, self.warm_items, self.item_dyn,
                     self.uu_src, self.uu_dst, self.uu_w, self.T_ref)

    def seen_lists(self):
        """Item đã thấy ở train cho mỗi user (để loại khỏi danh sách gợi ý)."""
        order = np.argsort(self.tr_u, kind="stable")
        u, i = self.tr_u[order], self.tr_i[order]
        starts = np.searchsorted(u, np.arange(self.n_users + 1))
        return [i[starts[k]:starts[k + 1]] for k in range(self.n_users)]

    def summary(self):
        return {"bộ dữ liệu": self.name, "user": self.n_users, "item": self.n_items,
                "cạnh train": len(self.tr_u), "mật độ": len(self.tr_u) / max(1, self.n_users * self.n_items),
                "item có cạnh train (warm)": int(self.warm_items.sum()),
                "item cold-start": int((~self.warm_items).sum()),
                "user đánh giá val": len(self.val_users), "user đánh giá test": len(self.test_users),
                "cạnh user–user": 0 if self.uu_src is None else len(self.uu_src),
                "T_fit (đồ thị lúc học)": str(self.fit.T_ref.date()) if self.fit is not None else "—",
                "cạnh đồ thị lúc học": len(self.fit.tr_u) if self.fit is not None else 0,
                "mẫu dương lúc học (cặp mới)": len(self.fit_pos_u) if self.fit_pos_u is not None else 0,
                "T_ref (hết train)": str(self.T_ref.date()), "T_test": str(self.T_test.date()),
                "T_end": str(self.T_end.date()),
                "cạnh đồ thị lúc test (làm mới ở T_test)": len(self.test_view.tr_u) if self.test_view is not None else 0}


def time_cuts(inter, val_days, test_days):
    T_end = inter["ts"].max()
    T_test = T_end - pd.Timedelta(days=test_days)
    T_val = T_test - pd.Timedelta(days=val_days)
    return T_val, T_test, T_end


def _edge_features(g, T_ref):
    """Gộp (user, item) ở train → đặc trưng cạnh động."""
    dt_last = ((T_ref - g["last_ts"]).dt.total_seconds() / DAY).clip(lower=0).values
    dt_first = ((T_ref - g["first_ts"]).dt.total_seconds() / DAY).clip(lower=0).values
    feats = np.stack([
        np.log1p(dt_last),                       # độ mới lần tương tác gần nhất (log ngày)
        np.log1p(dt_first),                      # đã gắn bó bao lâu
        np.log1p(g["n"].values),                 # số lần tương tác
        (g["n_reply"].values / g["n"].values),   # tỉ lệ là reply (thảo luận sâu)
        np.log1p(g["likes"].values),             # tổng like nhận được
        np.log1p(g["n_items"].values) if "n_items" in g else np.zeros(len(g)),   # số video (đề tài 2)
    ], axis=1).astype(np.float32)
    names = ["log_dt_last", "log_dt_first", "log_count", "reply_share", "log_likes", "log_n_videos"]
    return feats, names


def _positives(win, train_pairs, uidx, iidx, col):
    """Cặp (user, item) trong cửa sổ, user thuộc tập train, item chưa tương tác ở train."""
    w = win[win["user_id"].isin(uidx.index) & win[col].isin(iidx.index)][["user_id", col]].drop_duplicates()
    u, i = uidx[w["user_id"]].values, iidx[w[col]].values
    key = u.astype(np.int64) * (len(iidx) + 1) + i
    keep = ~np.isin(key, train_pairs)
    u, i = u[keep], i[keep]
    order = np.argsort(u, kind="stable")
    u, i = u[order], i[order]
    users, starts = np.unique(u, return_index=True)
    pos = np.split(i, starts[1:])
    return users, pos


def item_dynamics(train, col, item_index, T_ref, published=None, uploads=None):
    """Đặc trưng ĐỘNG của item tại T_ref (tính lại cho mỗi đồ thị: lúc học T_fit, lúc đánh giá T_val):
      - độ 'nóng' (chỉ từ tương tác trước T_ref): số tương tác 7/30 ngày cuối, tổng, số user mới 30 ngày, đà tăng
      - published (đề tài 1, ngày đăng của từng video): tuổi video tại T_ref; video đăng SAU T_ref (trong cửa sổ cần
        dự đoán) có tuổi âm → cờ 'video sắp đăng' + số ngày tới lúc đăng. Giả định: hệ gợi ý chạy lại hằng ngày nên
        video mới được đưa vào danh sách ứng viên ngay khi đăng (mọi mô hình dùng chung tập ứng viên này).
      - uploads (đề tài 2, bảng channel_id + published_at của MỌI video kênh đăng): số video đăng 30 ngày trước T_ref,
        số ngày từ video gần nhất (nhịp hoạt động của KOL)."""
    t = train[[col, "user_id", "ts"]]
    tot = t.groupby(col).size()
    r7 = t[t["ts"] >= T_ref - pd.Timedelta(days=7)].groupby(col).size()
    r30 = t[t["ts"] >= T_ref - pd.Timedelta(days=30)].groupby(col).size()
    first = t.groupby([col, "user_id"])["ts"].min()
    new30 = first[first >= T_ref - pd.Timedelta(days=30)].groupby(level=0).size()
    X = np.stack([np.log1p(s.reindex(item_index).fillna(0).values) for s in (r7, r30, tot, new30)], axis=1)
    X = np.concatenate([X, (X[:, 1] - np.log1p(np.expm1(X[:, 2]) / 12))[:, None]], axis=1)   # đà tăng so với TB
    extra = []
    if published is not None:
        age = ((T_ref - pd.to_datetime(pd.Series(published), utc=True)).dt.total_seconds() / DAY).fillna(3650).values
        extra += [np.log1p(np.clip(age, 0, None)), (age < 0).astype(float), np.log1p(np.clip(-age, 0, None))]
    if uploads is not None:
        up = uploads[uploads["published_at"] < T_ref]
        n30 = up[up["published_at"] >= T_ref - pd.Timedelta(days=30)].groupby("channel_id").size()
        last = up.groupby("channel_id")["published_at"].max()
        since = ((T_ref - last).dt.total_seconds() / DAY).reindex(item_index).fillna(3650).values
        extra += [np.log1p(n30.reindex(item_index).fillna(0).values), np.log1p(np.clip(since, 0, None))]
    if extra:
        X = np.concatenate([X, np.stack(extra, axis=1)], axis=1)
    return ((X - X.mean(0)) / (X.std(0) + 1e-6)).astype(np.float32)


def _sample_users(users, pos, max_users, seed):
    if max_users and len(users) > max_users:
        k = np.sort(np.random.default_rng(seed).choice(len(users), max_users, replace=False))
        return users[k], [pos[j] for j in k]
    return users, pos


def _uu_edges(train, uidx):
    r = train[(train["kind"] == 1) & train["target_user"].notna()]
    r = r[r["user_id"].isin(uidx.index) & r["target_user"].isin(uidx.index) & (r["user_id"] != r["target_user"])]
    if r.empty:
        return None, None, None
    g = r.groupby(["user_id", "target_user"]).size().reset_index(name="w")
    return (uidx[g["user_id"]].values.astype(np.int64), uidx[g["target_user"]].values.astype(np.int64),
            g["w"].values.astype(np.float32))


def _aggregate(t, col, with_n_items):
    agg = dict(n=("rid", "size"), n_reply=("is_reply", "sum"), likes=("likes", "sum"),
               first_ts=("ts", "min"), last_ts=("ts", "max"))
    if with_n_items:
        agg["n_items"] = ("video_id", "nunique")
    return t.assign(is_reply=t["kind"] == 1).groupby(["user_id", col]).agg(**agg).reset_index()


def _graph_at(d, inter, T, col, uidx, iidx, with_n_items=False):
    """Đồ thị user–item dựng từ tương tác TRƯỚC T (user/item index cố định như d); đặc trưng cạnh & độ nóng tại T."""
    before = inter[inter["ts"] < T]
    t = before[before["user_id"].isin(uidx.index) & before[col].isin(iidx.index)]
    g = _aggregate(t, col, with_n_items)
    gu, gi = uidx[g["user_id"]].values.astype(np.int64), iidx[g[col]].values.astype(np.int64)
    feats, _ = _edge_features(g, T)
    warm = np.zeros(d.n_items, bool)
    warm[gi] = True
    uu = _uu_edges(before, uidx)
    return Graph(gu, gi, feats, warm, item_dynamics(before, col, d.item_ids, T, **d.extra.get("dyn_kw", {})),
                 *uu, T_ref=T)


def attach_fit_graph(d, inter, col, uidx, iidx, fit_days=30, with_n_items=False):
    """Dựng đồ thị lúc HỌC tại T_fit = T_ref − fit_days và mẫu dương = cặp (user, item) MỚI trong [T_fit, T_ref).
    Lý do: nếu mẫu dương nằm sẵn trong đồ thị lan truyền, GNN học 'nhận ra cạnh đã có' — trong khi ở test cạnh cần
    đoán CHƯA có trong đồ thị → mô hình lệch. Cách này làm bài toán lúc học giống hệt lúc test (không rò rỉ)."""
    T_fit = d.T_ref - pd.Timedelta(days=fit_days)
    d.fit = _graph_at(d, inter, T_fit, col, uidx, iidx, with_n_items)
    win = inter[(inter["ts"] >= T_fit) & (inter["ts"] < d.T_ref)]
    users, pos = _positives(win, d.fit.tr_u * (d.n_items + 1) + d.fit.tr_i, uidx, iidx, col)
    d.fit_pos_u = np.repeat(users, [len(p) for p in pos]).astype(np.int64)
    d.fit_pos_i = np.concatenate(pos).astype(np.int64) if len(pos) else np.zeros(0, np.int64)
    return d


def attach_test_view(d, inter, col, uidx, iidx, with_n_items=False, max_eval_users=20000, seed=0):
    """`d.test_view`: bản RecData với đồ thị LÀM MỚI tại T_test (gồm tương tác giai đoạn val). Dương tính test = cặp
    (user, item) mới trong [T_test, T_end] so với đồ thị làm mới này; item đã xem (cả ở val) bị loại khỏi gợi ý.
    Cùng tập user/item/index với d nên trọng số mô hình dùng được cho cả hai; chỉ đồ thị & danh sách test khác.
    Mô hình KHÔNG học lại — chỉ đổi đồ thị lan truyền (`set_graph`) và baseline tĩnh dựng lại từ view này."""
    g = _graph_at(d, inter, d.T_test, col, uidx, iidx, with_n_items)
    pairs = g.tr_u * (d.n_items + 1) + g.tr_i
    tu, tp = _sample_users(*_positives(inter[inter["ts"] >= d.T_test], pairs, uidx, iidx, col), max_eval_users, seed + 1)
    d.test_view = replace(d, tr_u=g.tr_u, tr_i=g.tr_i, edge_feat=g.edge_feat, warm_items=g.warm_items,
                          item_dyn=g.item_dyn, uu_src=g.uu_src, uu_dst=g.uu_dst, uu_w=g.uu_w, T_ref=d.T_test,
                          test_users=tu, test_pos=tp, test_view=None)
    d.test_users, d.test_pos = tu, tp
    return d


def prepare_videos(inter, videos, item_feat_fn=None, min_user_items=5, val_days=30, test_days=30,
                   max_eval_users=20000, seed=0, fit_days=30, extra_items=None):
    """Đề tài 1: gợi ý VIDEO.
    extra_items: video_id thêm vào tập item dù KHÔNG có tương tác (vd mọi video dài đăng trong các cửa sổ dự đoán) —
    để tập ứng viên không bị lọc ngầm theo "có comment" (thông tin tương lai)."""
    T_val, T_test, T_end = time_cuts(inter, val_days, test_days)
    train = inter[inter["ts"] < T_val]
    g = (train.assign(is_reply=train["kind"] == 1)
         .groupby(["user_id", "video_id"])
         .agg(n=("rid", "size"), n_reply=("is_reply", "sum"), likes=("likes", "sum"),
              first_ts=("ts", "min"), last_ts=("ts", "max")).reset_index())
    ucount = g.groupby("user_id")["video_id"].size()
    users = np.sort(ucount[ucount >= min_user_items].index.values)
    g = g[g["user_id"].isin(users)].reset_index(drop=True)

    # item = mọi video đã crawl (kể cả video mới chỉ xuất hiện ở val/test → cold-start)
    item_ids = np.asarray(inter["video_id"].unique(), dtype=object)
    if extra_items is not None:
        item_ids = np.union1d(item_ids, np.asarray(extra_items, dtype=object))
    item_ids = np.sort(item_ids)
    uidx = pd.Series(np.arange(len(users)), index=users)
    iidx = pd.Series(np.arange(len(item_ids)), index=item_ids)
    tr_u, tr_i = uidx[g["user_id"]].values.astype(np.int64), iidx[g["video_id"]].values.astype(np.int64)
    feats, names = _edge_features(g, T_val)
    warm = np.zeros(len(item_ids), bool)
    warm[tr_i] = True
    pairs = tr_u * (len(item_ids) + 1) + tr_i
    vu, vp = _sample_users(*_positives(inter[(inter["ts"] >= T_val) & (inter["ts"] < T_test)], pairs, uidx, iidx,
                                       "video_id"), max_eval_users, seed)
    tu, tp = _sample_users(*_positives(inter[inter["ts"] >= T_test], pairs, uidx, iidx, "video_id"),
                           max_eval_users, seed + 1)
    meta = videos.set_index("video_id").reindex(item_ids)
    chans = np.sort(meta["channel_id"].dropna().unique())
    cidx = pd.Series(np.arange(len(chans)), index=chans)
    group = cidx.reindex(meta["channel_id"].values).fillna(-1).astype(int).values
    uu = _uu_edges(train, uidx)
    d = RecData("Đề tài 1 · gợi ý video", len(users), len(item_ids), users, item_ids, tr_u, tr_i, feats, names,
                vu, vp, tu, tp, warm, T_val, T_test, T_end, *uu, item_group=group, n_groups=len(chans),
                item_meta=meta.reset_index())
    d.extra["channel_ids"] = chans
    d.extra["dyn_kw"] = dict(published=meta["published_at"].values)
    d.item_dyn = item_dynamics(train, "video_id", item_ids, T_val, **d.extra["dyn_kw"])
    if item_feat_fn is not None:
        d.item_feat = item_feat_fn(d)
    if fit_days:
        attach_fit_graph(d, inter, "video_id", uidx, iidx, fit_days)
    attach_test_view(d, inter, "video_id", uidx, iidx, False, max_eval_users, seed)
    return d


FULL_CAND_SINCE, FULL_CAND_UNTIL = "2026-06-01", "2026-11-01"


def full_candidate_items(videos, since=FULL_CAND_SINCE, until=FULL_CAND_UNTIL, log=print):
    """Tập ứng viên KHÔNG lọc theo tương lai cho đề tài 1: mọi video dài (> 60 s, không live, comment bật) đăng trong
    [since, until) — kể cả video không có comment nào. crawl_v2 chỉ crawl video có commentCount ≥ 100 (đo SAU cửa sổ
    test) → local/crawl_supplement.py đã crawl bù toàn bộ video dài trong khoảng này. Truyền vào
    prepare_videos(extra_items=...)."""
    pub = pd.to_datetime(videos["published_at"], utc=True)
    w = videos[(pub >= since) & (pub < until) & (videos["duration_s"] > 60) & (videos["live"] == "none")
               & videos["comments"].notna()]
    cov = float(w["crawled"].mean()) if len(w) else 1.0
    msg = f"tập ứng viên đầy đủ {since}…{until}: {int(w['crawled'].sum()):,}/{len(w):,} video dài đã crawl ({cov:.1%})"
    log(("⚠️  " if cov < 0.99 else "✓ ") + msg + (" — THIẾU: chép data_v2/comments bổ sung (crawl_supplement) rồi "
                                                  "chạy lại build()" if cov < 0.99 else ""))
    return w.loc[w["crawled"], "video_id"].values


def prepare_channels(inter, channels, videos=None, min_user_inter=3, val_days=30, test_days=30, max_eval_users=30000,
                     seed=0, fit_days=30):
    """Đề tài 2: gợi ý KÊNH/KOL mới cho khán giả (dự đoán dòng chảy khán giả giữa các KOL)."""
    T_val, T_test, T_end = time_cuts(inter, val_days, test_days)
    train = inter[inter["ts"] < T_val]
    g = (train.assign(is_reply=train["kind"] == 1)
         .groupby(["user_id", "channel_id"])
         .agg(n=("rid", "size"), n_reply=("is_reply", "sum"), likes=("likes", "sum"),
              n_items=("video_id", "nunique"), first_ts=("ts", "min"), last_ts=("ts", "max")).reset_index())
    ucount = g.groupby("user_id")["n"].sum()
    users = np.sort(ucount[ucount >= min_user_inter].index.values)
    g = g[g["user_id"].isin(users)].reset_index(drop=True)
    item_ids = np.sort(channels["channel_id"].unique())
    g = g[g["channel_id"].isin(item_ids)]
    uidx = pd.Series(np.arange(len(users)), index=users)
    iidx = pd.Series(np.arange(len(item_ids)), index=item_ids)
    tr_u, tr_i = uidx[g["user_id"]].values.astype(np.int64), iidx[g["channel_id"]].values.astype(np.int64)
    feats, names = _edge_features(g, T_val)
    warm = np.zeros(len(item_ids), bool)
    warm[tr_i] = True
    pairs = tr_u * (len(item_ids) + 1) + tr_i
    vu, vp = _sample_users(*_positives(inter[(inter["ts"] >= T_val) & (inter["ts"] < T_test)], pairs, uidx, iidx,
                                       "channel_id"), max_eval_users, seed)
    tu, tp = _sample_users(*_positives(inter[inter["ts"] >= T_test], pairs, uidx, iidx, "channel_id"),
                           max_eval_users, seed + 1)
    meta = channels.set_index("channel_id").reindex(item_ids).reset_index()
    uu = _uu_edges(train, uidx)
    d = RecData("Đề tài 2 · gợi ý KOL", len(users), len(item_ids), users, item_ids, tr_u, tr_i, feats, names,
                vu, vp, tu, tp, warm, T_val, T_test, T_end, *uu, item_meta=meta)
    d.item_feat = channel_features(meta)
    if videos is not None:                    # nhịp đăng video của KOL (metadata mọi video, kể cả chưa crawl comment)
        up = videos[["channel_id", "published_at"]].dropna()
        d.extra["dyn_kw"] = dict(uploads=up.assign(published_at=pd.to_datetime(up["published_at"], utc=True)))
    d.item_dyn = item_dynamics(train, "channel_id", item_ids, T_val, **d.extra.get("dyn_kw", {}))
    if fit_days:
        attach_fit_graph(d, inter, "channel_id", uidx, iidx, fit_days, with_n_items=True)
    attach_test_view(d, inter, "channel_id", uidx, iidx, True, max_eval_users, seed)
    return d


def prepared_path(name):
    from .paths import WORK
    return os.path.join(WORK, "prepared", f"{name}.pkl")


def save_prepared(d, name, log=print):
    """Lưu RecData đã chuẩn bị (gồm đồ thị T_fit/T_val/T_test, đặc trưng item, tập val/test) → work/prepared/<name>.pkl.
    Notebook 01 gọi sau khi làm sạch + dựng đồ thị; notebook 02 chỉ nạp file này (không đọc lại ~2 GB tương tác)."""
    import pickle
    import time
    from .data_build import _safe_replace
    p = prepared_path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    meta = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "summary": d.summary()}
    tmp = p + ".tmp"
    with open(tmp, "wb") as f:
        pickle.dump({"meta": meta, "data": d}, f, protocol=pickle.HIGHEST_PROTOCOL)
    _safe_replace(tmp, p)
    log(f"💾 đã lưu {p} ({os.path.getsize(p) / 2**20:.0f} MB)")
    return p


def load_prepared(name, log=print):
    """Nạp RecData do notebook 01 lưu. Copy về đĩa local trước (đọc tuần tự 1 lần nhanh hơn đọc qua Drive FUSE)."""
    import pickle
    import shutil
    import tempfile
    from .paths import WORK
    p = prepared_path(name)
    if not os.path.exists(p):
        raise FileNotFoundError(f"Chưa có {p} — chạy notebook 01 (mục 5) trước")
    srcs = glob.glob(os.path.join(WORK, "interactions", "part-*.parquet")) + glob.glob(os.path.join(WORK, "video_emb.npz"))
    src_mtime = max([os.path.getmtime(x) for x in srcs] + [0])
    local = os.path.join(tempfile.gettempdir(), f"prepared_{name}.pkl")
    shutil.copyfile(p, local)
    with open(local, "rb") as f:
        obj = pickle.load(f)
    log(f"📦 nạp {p} (tạo lúc {obj['meta']['created']})")
    if src_mtime > os.path.getmtime(p):
        log("⚠️  dữ liệu trong work/ MỚI HƠN file này → chạy lại notebook 01 nếu muốn dùng dữ liệu mới nhất")
    return obj["data"]


def channel_features(meta):
    """Đặc trưng kênh: quy mô (log), thể loại (one-hot), made-for-kids. Chuẩn hoá z-score."""
    num = np.stack([np.log1p(meta["subscribers"].fillna(0).values), np.log1p(meta["video_count"].fillna(0).values),
                    np.log1p(meta["total_views"].fillna(0).values),
                    meta["made_for_kids"].fillna(False).astype(float).values], axis=1)
    num = (num - num.mean(0)) / (num.std(0) + 1e-6)
    genres = meta["genre"].fillna("unknown")
    oh = pd.get_dummies(genres).values.astype(np.float32)
    return np.concatenate([num, oh], axis=1).astype(np.float32)

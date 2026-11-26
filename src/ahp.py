"""
Lớp RA QUYẾT ĐỊNH (DSS) đặt trên đầu ra của GNN.

AHP (Saaty): ma trận so sánh cặp A → trọng số = vector riêng của λ_max; CI = (λ_max − n)/(n − 1); CR = CI/RI < 0.1.
TOPSIS: chuẩn hoá vector → nhân trọng số → khoảng cách tới phương án lý tưởng tốt/xấu → C = d⁻/(d⁺ + d⁻).

Đề tài 1 — rerank_ahp(): sắp xếp lại top-N của GNN theo 4 tiêu chí (liên quan, độ mới, độ nóng, đa dạng kênh)
           với trọng số AHP → đo đánh đổi độ chính xác ↔ độ mới/đa dạng.
Đề tài 2 — kol_backtest(): chọn bộ KOL cho 1 phân khúc khán giả bằng dữ liệu TRƯỚC T_ref, rồi đo số khán giả MỚI
           thật sự tiếp cận được trong giai đoạn test → so sánh chiến lược (GNN+AHP vs subscriber vs phổ biến…).
"""
import numpy as np
import pandas as pd
import torch

RI = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}


def ahp(A):
    A = np.asarray(A, float)
    n = len(A)
    vals, vecs = np.linalg.eig(A)
    k = int(np.argmax(vals.real))
    w = np.abs(vecs[:, k].real)
    w /= w.sum()
    lam = float(vals[k].real)
    ci = (lam - n) / (n - 1) if n > 2 else 0.0
    cr = ci / RI.get(n, 1.49) if RI.get(n, 1.49) > 0 else 0.0
    return w, lam, ci, cr


def pairwise_from_priorities(p):
    """Mức ưu tiên 1–9 → ma trận so sánh cặp (làm tròn về thang Saaty nguyên → có sai lệch nhất quán nhỏ, thực tế)."""
    n = len(p)
    A = np.ones((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            r = p[i] / p[j]
            v = min(9, round(r)) if r >= 1 else 1 / min(9, round(1 / r))
            A[i, j], A[j, i] = v, 1 / v
    return A


def topsis(X, w, benefit):
    X = np.asarray(X, float)
    V = X / (np.sqrt((X ** 2).sum(0)) + 1e-12) * w
    best = np.where(benefit, V.max(0), V.min(0))
    worst = np.where(benefit, V.min(0), V.max(0))
    dp = np.sqrt(((V - best) ** 2).sum(1))
    dm = np.sqrt(((V - worst) ** 2).sum(1))
    return dm / (dp + dm + 1e-12)


# ─────────────────────────────────────────────────────────────────────
# ĐỀ TÀI 1: rerank danh sách gợi ý video
# ─────────────────────────────────────────────────────────────────────
def rerank_ahp(score_fn, data, users, weights, N=50, K=20, device="cpu", batch=512, pool_per_channel=0,
               max_per_channel=None, div_strength=2.0):
    """weights: (liên quan, độ mới, độ nóng, đa dạng kênh) từ AHP. Trả về list top-K item mỗi user.
    Đa dạng: tham lam kiểu MMR — mỗi lần chọn, phạt item thuộc kênh đã có trong danh sách (w_div·div_strength·số lần).
    pool_per_channel=M: tập ứng viên = top-N chung ∪ M video điểm cao nhất của MỖI kênh. Nếu chỉ lấy top-N chung, fan
      1 kênh có top-50 toàn kênh đó → phạt đa dạng không có gì để chọn thay.
    max_per_channel: trần cứng số video mỗi kênh trong top-K (None = không giới hạn)."""
    seen = data.seen_lists()
    meta = data.item_meta
    age = ((data.T_ref - pd.to_datetime(meta["published_at"], utc=True)).dt.total_seconds() / 86400).clip(lower=0)
    fresh = -np.log1p(age.fillna(age.max()).values)                     # càng mới càng cao
    hot = data.item_dyn[:, 1] if data.item_dyn is not None else np.zeros(data.n_items)
    z = lambda x: (x - x.mean()) / (x.std() + 1e-9)
    fresh, hot = z(fresh), z(hot)
    grp = data.item_group
    w_rel, w_fresh, w_hot, w_div = weights
    if pool_per_channel:
        by_ch = [torch.as_tensor(np.where(grp == g)[0], device=device) for g in np.unique(grp[grp >= 0])]
    out = []
    for b0 in range(0, len(users), batch):
        ub = users[b0:b0 + batch]
        with torch.no_grad():
            S = score_fn(torch.as_tensor(ub, device=device)).float().to(device).clone()
        for r, u in enumerate(ub):
            S[r, torch.as_tensor(seen[u], device=device)] = -float("inf")
        top = S.topk(N, dim=1)
        cand, rel = top.indices.cpu().numpy(), top.values.cpu().numpy()
        if pool_per_channel:
            extra = []
            for its in by_ch:
                t = S[:, its].topk(min(pool_per_channel, len(its)), dim=1)
                extra.append(its[t.indices])
            extra = torch.cat(extra, 1).cpu().numpy()
            S_cpu = S.cpu().numpy()
        for r in range(len(ub)):
            c = cand[r]
            if pool_per_channel:
                c = np.unique(np.concatenate([c, extra[r]]))
                c = c[np.isfinite(S_cpu[r, c])]
                s = S_cpu[r, c]
            else:
                s = rel[r]
            s = (s - s.mean()) / (s.std() + 1e-9)
            base = w_rel * s + w_fresh * fresh[c] + w_hot * hot[c]
            g = grp[c] + 1                                          # +1: kênh −1 (không rõ) → 0
            cnt = np.zeros(int(grp.max()) + 2)
            chosen = []
            avail = np.ones(len(c), bool)
            for _ in range(min(K, len(c))):
                pen = cnt[g]
                v = np.where(avail, base - w_div * div_strength * pen, -np.inf)
                if max_per_channel:
                    v[pen >= max_per_channel] = -np.inf
                k = int(np.argmax(v))
                if not np.isfinite(v[k]):
                    break
                chosen.append(c[k]); cnt[g[k]] += 1
                avail[k] = False
            out.append(np.array(chosen))
    return out


def list_metrics(lists, users, positives, data, K=20):
    """Chỉ số cho danh sách đã rerank: Recall/NDCG@K + đa dạng kênh, độ mới (tuổi TB, ngày), độ phủ."""
    pos_map = {u: set(p.tolist()) for u, p in zip(users, positives)}
    meta = data.item_meta
    age = ((data.T_ref - pd.to_datetime(meta["published_at"], utc=True)).dt.total_seconds() / 86400).clip(lower=0).values
    disc = 1 / np.log2(np.arange(2, K + 2))
    rec, ndcg, div, ages, cov = [], [], [], [], set()
    seen = data.seen_lists()
    grp = data.item_group
    nc_hit = nc_tot = 0
    nc_share = []
    for u, L in zip(users, lists):
        P = pos_map[u]
        if not P:
            continue
        known = set(grp[seen[u]].tolist())                       # kênh user đã từng tương tác
        newP = [i for i in P if grp[i] not in known]
        nc_tot += len(newP); nc_hit += sum(i in L[:K] for i in newP)
        nc_share.append(np.mean([grp[i] not in known for i in L[:K]]) if len(L) else 0.0)
        h = np.array([i in P for i in L[:K]], float)
        rec.append(h.sum() / len(P))
        ndcg.append((h * disc[:len(h)]).sum() / disc[:min(len(P), K)].sum())
        div.append(len(set(data.item_group[L[:K]])) / K)
        ages.append(np.nanmedian(age[L[:K]]))
        cov.update(L[:K].tolist())
    return {f"Recall@{K}": np.mean(rec), f"NDCG@{K}": np.mean(ndcg), f"Diversity@{K}": np.mean(div),
            "Tuổi video TB (ngày)": float(np.mean(ages)), f"Coverage@{K}": len(cov) / data.n_items,
            f"Recall kênh mới@{K}": nc_hit / max(1, nc_tot), "% gợi ý ở kênh mới": float(np.mean(nc_share))}


# ─────────────────────────────────────────────────────────────────────
# ĐỀ TÀI 2: backtest quyết định chọn KOL
# ─────────────────────────────────────────────────────────────────────
def kol_backtest(score_fn, data, inter, segment_users, k_kol=5, weights=None, device="cpu", top_n=5,
                 cost_col="subscribers", budget=None):
    """
    segment_users: index user (phân khúc mục tiêu của nhãn hàng, xác định từ dữ liệu TRƯỚC T_ref).
    Chiến lược 'GNN + AHP/TOPSIS': với mỗi KOL, tiêu chí =
        (1) khán giả MỚI dự kiến: số user trong phân khúc có KOL này trong top-N gợi ý của GNN (chưa là fan)
        (2) độ nóng gần đây (user mới 30 ngày), (3) quy mô fan hiện có trong phân khúc, (4) chi phí (subscriber, cost)
    Kết quả THẬT: số user phân khúc bắt đầu tương tác với ≥1 KOL được chọn trong giai đoạn TEST (sau T_test).
    """
    seen = data.seen_lists()
    seg = np.asarray(segment_users)
    pred_reach = np.zeros(data.n_items)
    for b0 in range(0, len(seg), 1024):
        ub = seg[b0:b0 + 1024]
        with torch.no_grad():
            S = score_fn(torch.as_tensor(ub, device=device)).float().to(device).clone()
        for r, u in enumerate(ub):
            if len(seen[u]):
                S[r, torch.as_tensor(seen[u], device=device)] = -float("inf")
        top = S.topk(min(top_n, data.n_items - 1), dim=1).indices.cpu().numpy()
        np.add.at(pred_reach, top.ravel(), 1)
    fans = np.zeros(data.n_items)
    segset = set(seg.tolist())
    for u, i in zip(data.tr_u, data.tr_i):
        if u in segset:
            fans[i] += 1
    hot = data.item_dyn[:, 3] if data.item_dyn is not None else np.zeros(data.n_items)
    cost = np.log1p(data.item_meta[cost_col].fillna(0).values)
    X = np.stack([pred_reach, hot - hot.min(), fans, cost], axis=1)
    w = np.array(weights if weights is not None else [0.5, 0.2, 0.1, 0.2])
    score = topsis(X + 1e-9, w, np.array([True, True, True, False]))
    # khán giả MỚI thật sự trong test
    uidx = pd.Series(np.arange(data.n_users), index=data.user_ids)
    iidx = pd.Series(np.arange(data.n_items), index=data.item_ids)
    te = inter[(inter["ts"] >= data.T_test) & inter["user_id"].isin(data.user_ids[seg])]
    te = te[te["channel_id"].isin(data.item_ids)][["user_id", "channel_id"]].drop_duplicates()
    tu, ti = uidx[te["user_id"]].values, iidx[te["channel_id"]].values
    seen_pairs = set(zip(data.tr_u.tolist(), data.tr_i.tolist()))
    new_by_item = {}
    for u, i in zip(tu, ti):
        if (u, i) not in seen_pairs:
            new_by_item.setdefault(i, set()).add(u)

    def reach(sel):
        s = set()
        for i in sel:
            s |= new_by_item.get(i, set())
        return len(s)

    subs = data.item_meta["subscribers"].fillna(0).values
    strategies = {
        "GNN + AHP/TOPSIS (đề xuất)": np.argsort(-score)[:k_kol],
        "Chỉ GNN (khán giả mới dự kiến)": np.argsort(-pred_reach)[:k_kol],
        "Nhiều subscriber nhất": np.argsort(-subs)[:k_kol],
        "Phổ biến nhất trong phân khúc (fan hiện có)": np.argsort(-fans)[:k_kol],
        "Đang nóng (user mới 30 ngày)": np.argsort(-hot)[:k_kol],
    }
    rng = np.random.default_rng(0)
    rand = np.mean([reach(rng.choice(data.n_items, k_kol, replace=False)) for _ in range(200)])
    rows = [{"Chiến lược": k, "KOL được chọn": ", ".join(str(n) for n in data.item_meta["name"].values[v]),
             "Khán giả mới thật sự (test)": reach(v)} for k, v in strategies.items()]
    rows.append({"Chiến lược": "Ngẫu nhiên (TB 200 lần)", "KOL được chọn": "—", "Khán giả mới thật sự (test)": rand})
    oracle = sorted(new_by_item, key=lambda i: -len(new_by_item[i]))[:k_kol]
    rows.append({"Chiến lược": "Oracle (biết trước tương lai — cận trên)",
                 "KOL được chọn": ", ".join(str(n) for n in data.item_meta["name"].values[oracle]),
                 "Khán giả mới thật sự (test)": reach(oracle)})
    return pd.DataFrame(rows), pd.DataFrame({"kênh": data.item_meta["name"].values, "khán giả mới dự kiến": pred_reach,
                                             "độ nóng": hot, "fan trong phân khúc": fans, "chi phí (log sub)": cost,
                                             "điểm TOPSIS": score}).sort_values("điểm TOPSIS", ascending=False)

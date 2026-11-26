"""
Đánh giá xếp hạng trên TOÀN BỘ item (không lấy mẫu âm), loại item user đã thấy ở train.

Chỉ số (trung bình theo user):
  Recall@K   = (# item đúng trong top-K) / (# item đúng)
  NDCG@K     = DCG@K / IDCG@K,  DCG = Σ 1/log2(vị trí+1) cho item đúng
  HitRate@K  = 1 nếu top-K có ≥1 item đúng
  MRR        = 1 / hạng của item đúng đầu tiên (xếp hạng đầy đủ)
  AUC        = P(điểm item đúng > điểm item sai)  — tính CHÍNH XÁC qua hạng, trên mọi item ứng viên
  Coverage@K = tỉ lệ item xuất hiện trong top-K của ít nhất 1 user
  ColdRecall@K (đề tài 1) = Recall chỉ tính trên item cold-start (video mới, không có cạnh train)
  Diversity@K (đề tài 1)  = số kênh khác nhau trong top-K / K
"""
import math

import numpy as np
import torch


def evaluate(score_fn, users, positives, seen, n_items, Ks=(10, 20), device="cpu", batch=512,
             cold_mask=None, item_group=None, curve_k=50, rank_metrics=True):
    """score_fn(u_tensor) → (B, n_items) điểm. seen: list item đã thấy theo user index.
    Trả về dict chỉ số + 'recall_curve' (Recall@1..curve_k).
    rank_metrics=False: bỏ MRR/AUC (cần sắp xếp TOÀN BỘ item) — dùng cho val mỗi epoch, chỉ cần Recall/NDCG."""
    maxK = max(max(Ks), curve_k)
    maxK = min(maxK, n_items - 1)
    Ks = [k for k in Ks if k <= maxK]
    acc = {f"Recall@{k}": 0.0 for k in Ks}
    acc.update({f"NDCG@{k}": 0.0 for k in Ks})
    acc.update({f"HitRate@{k}": 0.0 for k in Ks})
    acc.update({"MRR": 0.0, "AUC": 0.0})
    curve = np.zeros(maxK)
    covered = {k: set() for k in Ks}
    cold_hits = {k: 0.0 for k in Ks}
    cold_tot = 0
    div = {k: 0.0 for k in Ks}
    disc = 1.0 / torch.log2(torch.arange(2, maxK + 2, device=device).float())
    cdisc = disc.cumsum(0)                                       # IDCG@k với p item đúng = cdisc[min(p, k) − 1]
    cold_t = torch.as_tensor(cold_mask, device=device) if cold_mask is not None else None
    grp_t = torch.as_tensor(item_group, device=device) if item_group is not None else None
    n = len(users)
    for b0 in range(0, n, batch):
        ub = users[b0:b0 + batch]
        with torch.no_grad():
            # .to(device): baseline tĩnh (Popularity, ItemKNN, CBF) có thể tính điểm trên CPU; clone: score có thể là view
            S = score_fn(torch.as_tensor(ub, device=device)).float().to(device).clone()
        B = S.shape[0]
        # loại item đã thấy
        rows = np.concatenate([np.full(len(seen[u]), r) for r, u in enumerate(ub)]) if B else np.array([], int)
        cols = np.concatenate([seen[u] for u in ub]) if B else np.array([], int)
        if len(rows):
            S[torch.as_tensor(rows, device=device), torch.as_tensor(cols, device=device)] = -float("inf")
        n_seen = torch.tensor([len(seen[u]) for u in ub], device=device, dtype=torch.float)
        P = torch.zeros(B, n_items, dtype=torch.bool, device=device)
        prow = np.concatenate([np.full(len(positives[b0 + r]), r) for r in range(B)])
        pcol = np.concatenate([positives[b0 + r] for r in range(B)])
        P[torch.as_tensor(prow, device=device), torch.as_tensor(pcol, device=device)] = True
        P &= torch.isfinite(S)                                   # bỏ positive trùng item đã thấy
        npos = P.sum(1).float()
        top = S.topk(maxK, dim=1).indices
        hits = P.gather(1, top).float()
        valid = npos > 0
        for k in Ks:
            h = hits[:, :k]
            acc[f"Recall@{k}"] += float((h.sum(1) / npos.clamp(min=1))[valid].sum())
            acc[f"HitRate@{k}"] += float((h.sum(1) > 0)[valid].float().sum())
            dcg = (h * disc[:k]).sum(1)
            idcg = cdisc[(npos.clamp(min=1, max=k) - 1).long()]   # = Σ disc[:min(p,k)] (p=0 → disc[0])
            acc[f"NDCG@{k}"] += float((dcg / idcg)[valid].sum())
            covered[k].update(torch.unique(top[:, :k]).tolist())
            if cold_t is not None:
                cp = (P & cold_t[None, :])
                cold_hits[k] += float((cp.gather(1, top[:, :k])).sum())
            if grp_t is not None:
                g = grp_t[top[:, :k]].sort(dim=1).values             # số kênh khác nhau mỗi hàng = 1 + số lần đổi giá trị
                div[k] += float((1 + (g[:, 1:] != g[:, :-1]).sum(1)).sum()) / k
        if cold_t is not None:
            cold_tot += int((P & cold_t[None, :]).sum())
        curve += (hits.cumsum(1) / npos.clamp(min=1)[:, None])[valid].sum(0).cpu().numpy()
        if not rank_metrics:
            continue
        # hạng đầy đủ → MRR & AUC chính xác
        order = S.argsort(dim=1, descending=True)
        ranks = torch.empty_like(order)
        ranks.scatter_(1, order, torch.arange(n_items, device=device).expand(B, -1))
        pr = torch.where(P, ranks, torch.full_like(ranks, n_items))
        first = pr.min(1).values.float()
        acc["MRR"] += float((1.0 / (first + 1))[valid].sum())
        n_cand = n_items - n_seen
        sum_below = torch.where(P, (n_cand[:, None] - 1 - ranks.float()), torch.zeros_like(S)).sum(1)
        neg_below = sum_below - npos * (npos - 1) / 2
        auc = neg_below / (npos * (n_cand - npos)).clamp(min=1)
        acc["AUC"] += float(auc[valid].sum())
    n_valid = sum(1 for p in positives if len(p))
    out = {k: v / max(1, n_valid) for k, v in acc.items()}
    for k in Ks:
        out[f"Coverage@{k}"] = len(covered[k]) / n_items
        if cold_t is not None:
            out[f"ColdRecall@{k}"] = cold_hits[k] / max(1, cold_tot)
        if grp_t is not None:
            out[f"Diversity@{k}"] = div[k] / max(1, n_valid)
    out["recall_curve"] = (curve / max(1, n_valid)).tolist()
    out["n_users"] = n_valid
    return out


def count_params(model):
    """Tổng tham số (và tham số huấn luyện được) của mô hình torch; mô hình không tham số → 0."""
    if model is None or not hasattr(model, "parameters"):
        return 0, 0
    tot = sum(p.numel() for p in model.parameters())
    tr = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return tot, tr

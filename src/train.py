"""
Huấn luyện BPR (Bayesian Personalized Ranking) + dừng sớm theo Recall@K trên tập VAL (K=20; ít item thì nhỏ hơn).

  loss = −log σ(s(u, i⁺) − s(u, i⁻)) + λ·‖e₀‖²     (i⁺: cạnh train, i⁻: item ngẫu nhiên)
Mô hình GNN lan truyền toàn đồ thị ở mỗi bước (full-batch propagation), giống LightGCN gốc.
"""
import copy
import time

import numpy as np
import torch

from .metrics import evaluate


def scorer(model, device):
    """Hàm chấm điểm cho evaluate(): tính embedding 1 lần (no_grad) rồi U[u]·Iᵀ; hoặc model.score cho baseline."""
    if hasattr(model, "score"):
        return model.score
    model.eval()
    with torch.no_grad():
        U, I = model.embeddings(train=False)
    return lambda u: U[u] @ I.T


def _samplers(data, rng, tau_days, recent_neg_share):
    """Lấy mẫu cạnh dương theo ĐỘ MỚI (xác suất ∝ exp(−Δt/τ)) và mẫu âm trộn (ngẫu nhiên + item hoạt động gần đây).
    Lý do: tập test hỏi về tương tác TƯƠNG LAI (chủ yếu video mới) — học đều mọi tương tác quá khứ làm mô hình lệch
    về video cũ. Áp dụng CHUNG cho mọi mô hình huấn luyện được (so sánh công bằng)."""
    E = len(data.tr_u)
    dt_first = np.expm1(data.edge_feat[:, data.edge_feat_names.index("log_dt_first")])
    new_edges = np.where(dt_first <= (tau_days or 0))[0]
    if tau_days and len(new_edges) >= 1000:
        # MÔ PHỎNG BÀI TOÁN TEST: mẫu dương = cặp (user, item) BẮT ĐẦU tương tác trong τ ngày cuối của train
        # (tập test cũng là tương tác MỚI trong 30 ngày tới) → mô hình học "user sẽ bắt đầu xem gì mới".
        pos = lambda n: new_edges[rng.integers(0, len(new_edges), n)]
    elif tau_days:
        dt = np.expm1(data.edge_feat[:, data.edge_feat_names.index("log_dt_last")])
        p = np.exp(-dt / tau_days) + 0.05
        cdf = np.cumsum(p / p.sum())
        pos = lambda n: np.minimum(np.searchsorted(cdf, rng.random(n)), E - 1)
    else:
        pos = lambda n: rng.integers(0, E, n)
    active = np.unique(data.tr_i[np.expm1(data.edge_feat[:, data.edge_feat_names.index("log_dt_last")]) <= 30])
    active = np.union1d(active, np.where(~data.warm_items)[0])        # + item cold-start (video mới)
    if recent_neg_share > 0 and len(active) > 10:
        def neg(n):
            m = rng.random(n) < recent_neg_share
            out = rng.integers(0, data.n_items, n)
            out[m] = active[rng.integers(0, len(active), int(m.sum()))]
            return out
    else:
        neg = lambda n: rng.integers(0, data.n_items, n)
    return pos, neg


def _next_window_samplers(data, rng, recent_neg_share):
    """HUẤN LUYỆN DỰ ĐOÁN CỬA SỔ KẾ TIẾP: mẫu dương = cặp MỚI trong [T_fit, T_ref) (không nằm trong đồ thị lúc học);
    mẫu âm = nửa ngẫu nhiên, nửa item CÙNG THỜI ĐIỂM (item xuất hiện trong cửa sổ đó) → học phân biệt sở thích giữa
    các item cùng lúc, không chỉ học 'cũ hay mới'."""
    pu, pi = data.fit_pos_u, data.fit_pos_i
    pos = lambda n: rng.integers(0, len(pu), n)
    active = np.unique(pi)

    def neg(n):
        out = rng.integers(0, data.n_items, n)
        m = rng.random(n) < recent_neg_share
        out[m] = active[rng.integers(0, len(active), int(m.sum()))]
        return out
    return pos, neg, pu, pi


def fit(model, data, device="cpu", epochs=100, batch=4096, steps_per_epoch=None, lr=1e-3, l2=1e-4, patience=8,
        val_users_max=5000, eval_every=1, seed=0, val_k=20, tau_days=30, recent_neg_share=0.5, next_window=True,
        log=print):
    """next_window=True (mặc định, nếu dữ liệu có đồ thị lúc học): lan truyền trên đồ thị cắt ở T_fit, học cặp MỚI
    trong cửa sổ [T_fit, T_ref); đánh giá val trên đồ thị đầy đủ. False: cách cũ (học trên chính các cạnh của đồ thị)."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = model.to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    use_nw = next_window and getattr(data, "fit", None) is not None and len(data.fit_pos_u) >= 500
    if use_nw:
        sample_pos, sample_neg, pu_np, pi_np = _next_window_samplers(data, rng, recent_neg_share)
        tr_u, tr_i = torch.as_tensor(pu_np, device=device), torch.as_tensor(pi_np, device=device)
        g_fit, g_full = data.fit, data.full_graph()
    else:
        sample_pos, sample_neg = _samplers(data, rng, tau_days, recent_neg_share)
        tr_u = torch.as_tensor(data.tr_u, device=device)
        tr_i = torch.as_tensor(data.tr_i, device=device)
    if not steps_per_epoch:
        # 1 epoch ≈ 2 lượt qua tập mẫu dương (trước đây 120 bước × 4096 ≈ 24 lượt/epoch → học thuộc ngay epoch 1,
        # dừng sớm không còn tác dụng). Huấn luyện thường (dương = mọi cạnh, ~2 triệu) giới hạn 80 bước.
        steps_per_epoch = int(min(80, max(5, np.ceil(2 * len(tr_u) / batch))))
    swap = use_nw and hasattr(model, "set_graph")
    to_fit = (lambda: model.set_graph(g_fit)) if swap else (lambda: None)
    to_full = (lambda: model.set_graph(g_full)) if swap else (lambda: None)
    seen = data.seen_lists()
    vu, vp = data.val_users, data.val_pos
    if len(vu) > val_users_max:
        k = np.sort(rng.choice(len(vu), val_users_max, replace=False))
        vu, vp = vu[k], [vp[j] for j in k]
    vk = min(val_k, max(1, data.n_items // 3))           # đề tài 2 (115 KOL) dùng K=10
    m0 = evaluate(scorer(model, device), vu, vp, seen, data.n_items, Ks=(vk,), device=device, curve_k=vk,
                   rank_metrics=False)
    # epoch 0 (trước train) cũng là ứng viên: train không bao giờ làm mô hình TỆ HƠN điểm xuất phát (chọn theo VAL)
    hist = [{"epoch": 0, "loss": float("nan"), "time_s": 0.0, "val_recall": m0[f"Recall@{vk}"],
             "val_ndcg": m0[f"NDCG@{vk}"], "val_k": vk}]
    best, best_state, bad = m0[f"Recall@{vk}"], copy.deepcopy(model.state_dict()), 0
    t0 = time.time()
    for ep in range(1, epochs + 1):
        model.train()
        to_fit()
        tot = 0.0
        for _ in range(steps_per_epoch):
            e = torch.as_tensor(sample_pos(batch), device=device)
            u, p = tr_u[e], tr_i[e]
            n = torch.as_tensor(sample_neg(batch), device=device)
            U, I = model.embeddings(train=True)
            pu, pi, ni = U[u], I[p], I[n]
            loss = -torch.nn.functional.logsigmoid((pu * pi).sum(1) - (pu * ni).sum(1)).mean()
            loss = loss + l2 * (pu.pow(2).sum(1) + pi.pow(2).sum(1) + ni.pow(2).sum(1)).mean() / 2
            opt.zero_grad(); loss.backward(); opt.step()
            tot += loss.item()
        rec = {"epoch": ep, "loss": tot / steps_per_epoch, "time_s": time.time() - t0}
        to_full()
        if ep % eval_every == 0:
            m = evaluate(scorer(model, device), vu, vp, seen, data.n_items, Ks=(vk,), device=device, curve_k=vk,
                   rank_metrics=False)
            rec["val_recall"], rec["val_ndcg"], rec["val_k"] = m[f"Recall@{vk}"], m[f"NDCG@{vk}"], vk
            if rec["val_recall"] > best + 1e-5:
                best, bad, best_state = rec["val_recall"], 0, copy.deepcopy(model.state_dict())
            else:
                bad += 1
        hist.append(rec)
        log(f"      ep {ep:3d} loss {rec['loss']:.4f}  val R@{rec.get('val_k', '')} {rec.get('val_recall', float('nan')):.4f}"
            f"  ({rec['time_s']:.0f}s)")
        if bad >= patience:
            break
    if best_state is not None:
        model.load_state_dict(best_state)
    to_full()
    model.eval()
    model.train_mode = "dự đoán cửa sổ kế tiếp" if use_nw else "cạnh của đồ thị"
    hist[0]["steps_per_epoch"] = steps_per_epoch
    return model, hist

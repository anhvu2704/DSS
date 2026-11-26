"""
Mô hình — PyTorch thuần (không phụ thuộc PyG), chạy GPU trên Colab / CPU trên máy.

BASELINE
  Popularity        — gợi ý item được nhiều user tương tác nhất ở train
  RecentPopularity  — như trên nhưng chỉ đếm 30 ngày cuối train (bắt xu hướng)
  ItemKNN           — lọc cộng tác item-item (cosine), giữ 100 hàng xóm/item
  CBF               — content-based: hồ sơ user = trung bình vector nội dung item đã xem (chỉ đề tài 1)
  BPR-MF            — Matrix Factorization tối ưu BPR
  LightGCN          — GCN đơn giản hoá cho gợi ý (He et al., 2020), đồ thị nhị phân user–item
  GraphSAGE         — GNN tổng hợp trung bình hàng xóm + biến đổi phi tuyến, đồ thị tĩnh

MÔ HÌNH ĐỀ XUẤT — DynHeteroGNN (lõi chung 2 đề tài; tên trong báo cáo: TMH-GNN cho đề tài 1, DW-GNN cho đề tài 2)
  (1) TRỌNG SỐ CẠNH ĐỘNG học được:  w_ui = softplus(MLP([Time2Vec(Δt_last), Time2Vec(Δt_first),
        log số lần, tỉ lệ reply, log like, …]))  → cạnh mới / gắn bó sâu được lan truyền mạnh hơn.
        Chuẩn hoá đối xứng theo bậc có trọng số: ŵ = w / √(d_u · d_i).
  (2) ĐỒ THỊ DỊ THỂ: user–item (trọng số động), user–user (reply/@mention, cổng β học được),
        item–kênh (đề tài 1: video thuộc kênh, cổng γ) → thông tin kênh lan tới cả video mới.
  (3) ĐẶC TRƯNG NỘI DUNG ĐA PHƯƠNG THỨC: item khởi tạo = MLP(CLIP thumbnail ⊕ MiniLM tiêu đề ⊕ metadata tĩnh)
        (+ ID embedding nếu item có cạnh train, có ID-dropout) → gợi ý được item cold-start.
  (4) ATTENTION THEO TẦNG: biểu diễn cuối = Σ_l softmax(a)_l · H^(l) (học tầng nào quan trọng) thay vì trung bình.
  (5) [BIẾN THỂ, mặc định TẮT] ĐẦU LAI NỘI DUNG: điểm = ⟨U_u, I_i⟩ + α·cos(hồ sơ nội dung u, nội dung i).
        Hữu ích khi huấn luyện thường (bù cho lệch phân phối); với huấn luyện cửa sổ kế tiếp thì làm GIẢM kết quả
        (thử nghiệm ablation) → không dùng trong mô hình chính, giữ lại để báo cáo so sánh.
  HUẤN LUYỆN (train.py): dự đoán cửa sổ kế tiếp — lan truyền trên đồ thị cắt ở T_fit, học cặp MỚI trong [T_fit, T_ref).
  (6) NHÁNH KÊNH QUEN × ĐỘ MỚI (đề tài 1): điểm += a(user, kênh của video)·g(video) + b(video); a từ số video/độ gần
        lần tương tác cuối của user với kênh (trên đồ thị hiện hành), g, b = MLP đặc trưng động (tuổi video, độ nóng).
        Lý do: 69% tương tác test rơi vào kênh user đã theo dõi, 68% vào video ≤ 30 ngày tuổi — tích U·I không biểu diễn
        được tương tác 'kênh quen × video mới' nên thêm tường minh. Đề tài 2 dùng b(item) (nhịp đăng, độ nóng của KOL).
  (7) NHÁNH ĐỒNG KHÁN GIẢ (đề tài 2): điểm += s·Σ_c' r(u,c')·cos_đồng-khán-giả(c', c) — KOL mới gần KOL user đang xem.
  Lan truyền tuyến tính kiểu LightGCN (không phi tuyến giữa tầng) — ổn định, ít tham số.
  Cờ use_* để ABLATION từng thành phần.
"""
import math

import numpy as np
import pandas as pd
import torch
from torch import nn
import torch.nn.functional as F


# ─────────────────────────────────────────────────────────────────────
# TIỆN ÍCH ĐỒ THỊ
# ─────────────────────────────────────────────────────────────────────
def spmm(n_dst, dst, src, w, x):
    """out[dst] += w * x[src]  (message passing có trọng số, khả vi theo w và x)."""
    if FAST_SPMM and x.is_cuda:
        return _CSRSpMM.apply(w, x, _csr_struct(n_dst, dst, src, x.shape[0]))
    out = torch.zeros(n_dst, x.shape[1], device=x.device, dtype=x.dtype)
    out.index_add_(0, dst, x[src] * w[:, None])
    return out


# ── ĐƯỜNG CHẠY NHANH (GPU): cùng phép toán như trên nhưng dùng cuSPARSE thay cho index_add_ (atomic + tensor E×d
#    trung gian). Forward = CSR SpMM; backward: ∂x = Aᵀ·∂out (CSR chuyển vị), ∂w_e = ⟨∂out[dst_e], x[src_e]⟩ (SDDMM).
#    Đo trên GB10 (5,6 triệu cạnh, d=64): nhanh hơn 4–15 lần, ít bộ nhớ hơn; kết quả khác index_add_ chỉ ở sai số làm tròn
#    float32 (thứ tự cộng). Bật bằng BIGGDATA_FAST_SPMM=1 (script train local bật sẵn).
import os as _os
import warnings as _warnings

FAST_SPMM = _os.environ.get("BIGGDATA_FAST_SPMM", "0") == "1"
_warnings.filterwarnings("ignore", message=".*Sparse CSR tensor support is in beta.*")


class _CSRStruct:
    __slots__ = ("src", "n_dst", "n_src", "perm", "rowptr", "col", "perm_t", "rowptr_t", "col_t")


def _csr_struct(n_dst, dst, src, n_src):
    """Cấu trúc CSR (theo dst) + CSR chuyển vị (theo src) của danh sách cạnh — tính 1 lần cho mỗi bộ buffer đồ thị
    (lưu trên chính tensor dst; set_graph tạo buffer mới → tự tính lại)."""
    cache = getattr(dst, "_csr_cache", None)
    if cache is None:
        cache = []
        dst._csr_cache = cache
    for s in cache:
        if s.src is src and s.n_dst == n_dst and s.n_src == n_src:
            return s
    s = _CSRStruct()
    s.src, s.n_dst, s.n_src = src, n_dst, n_src
    for name, a, b, n in (("", dst, src, n_dst), ("_t", src, dst, n_src)):
        perm = torch.argsort(a, stable=True)
        rowptr = torch.zeros(n + 1, dtype=torch.int64, device=a.device)
        rowptr[1:] = torch.bincount(a, minlength=n).cumsum(0)
        setattr(s, "perm" + name, perm); setattr(s, "rowptr" + name, rowptr); setattr(s, "col" + name, b[perm])
    cache.append(s)
    return s


class _CSRSpMM(torch.autograd.Function):
    @staticmethod
    def forward(ctx, w, x, st):
        A = torch.sparse_csr_tensor(st.rowptr, st.col, w.detach()[st.perm], (st.n_dst, st.n_src))
        ctx.save_for_backward(w, x)
        ctx.st = st
        return A @ x.detach()

    @staticmethod
    def backward(ctx, go):
        w, x = ctx.saved_tensors
        st = ctx.st
        go = go.contiguous()
        gw = gx = None
        if ctx.needs_input_grad[1]:
            At = torch.sparse_csr_tensor(st.rowptr_t, st.col_t, w.detach()[st.perm_t], (st.n_src, st.n_dst))
            gx = At @ go
        if ctx.needs_input_grad[0]:
            P = torch.sparse_csr_tensor(st.rowptr, st.col, torch.zeros(len(st.col), device=go.device, dtype=go.dtype),
                                        (st.n_dst, st.n_src))
            v = torch.sparse.sampled_addmm(P, go, x.detach().T, beta=0.0).values()
            gw = torch.empty_like(w)
            gw[st.perm] = v
        return gw, gx, None


def sym_norm(u, i, w, n_u, n_i):
    du = torch.zeros(n_u, device=w.device).index_add_(0, u, w)
    di = torch.zeros(n_i, device=w.device).index_add_(0, i, w)
    return w / torch.sqrt(du[u].clamp(min=1e-8) * di[i].clamp(min=1e-8))


def _pca_basis(X, q):
    """q thành phần chính (X đã trừ trung bình) — XÁC ĐỊNH: SVD chính xác + quy ước dấu (phần tử lớn nhất mỗi cột > 0).
    Trước đây dùng torch.pca_lowrank (ngẫu nhiên) → mỗi lần tạo mô hình một phép chiếu khác → nạp lại trọng số đã lưu
    (tmh_gnn.pt, cache) cho đặc trưng nội dung SAI (R@20 0.320 → ~0.29)."""
    _, _, Vh = torch.linalg.svd(X.double(), full_matrices=False)
    V = Vh[:q].T
    V = V * torch.sign(V.gather(0, V.abs().argmax(0, keepdim=True)))
    return V.to(X.dtype)


class Time2Vec(nn.Module):
    """Mã hoá thời gian (Kazemi et al., 2019): [w0·t + b0, sin(W·t + B)]."""

    def __init__(self, k=8):
        super().__init__()
        self.lin = nn.Linear(1, 1)
        self.per = nn.Linear(1, k - 1)

    def forward(self, t):
        t = t[:, None]
        return torch.cat([self.lin(t), torch.sin(self.per(t))], dim=1)


# ─────────────────────────────────────────────────────────────────────
# BASELINE KHÔNG HUẤN LUYỆN
# ─────────────────────────────────────────────────────────────────────
class Popularity:
    name = "Popularity"

    def __init__(self, data, device="cpu"):
        cnt = np.bincount(data.tr_i, minlength=data.n_items).astype(np.float32)
        self.s = torch.as_tensor(cnt, device=device)

    def score(self, u):
        return self.s[None, :].expand(len(u), -1)


class RecentPopularity(Popularity):
    name = "RecentPopularity"

    def __init__(self, data, device="cpu", days=30):
        dt = np.expm1(data.edge_feat[:, data.edge_feat_names.index("log_dt_last")])
        m = dt <= days
        cnt = np.bincount(data.tr_i[m], minlength=data.n_items).astype(np.float32)
        cnt += 1e-3 * np.bincount(data.tr_i, minlength=data.n_items)       # phá hoà bằng độ phổ biến tổng
        self.s = torch.as_tensor(cnt, device=device)


class ItemKNN:
    name = "ItemKNN"

    def __init__(self, data, device="cpu", k=100):
        import scipy.sparse as sp
        R = sp.csr_matrix((np.ones(len(data.tr_u), np.float32), (data.tr_u, data.tr_i)),
                          shape=(data.n_users, data.n_items))
        norms = np.sqrt(np.asarray(R.power(2).sum(0)).ravel()) + 1e-8
        Rn = R.multiply(1 / norms).tocsc()
        S = (Rn.T @ Rn).tocsr()
        S.setdiag(0)
        S.eliminate_zeros()
        rows, cols, vals = [], [], []
        for r in range(S.shape[0]):                     # giữ k hàng xóm mạnh nhất mỗi item
            a, b = S.indptr[r], S.indptr[r + 1]
            if b - a == 0:
                continue
            idx, v = S.indices[a:b], S.data[a:b]
            if len(v) > k:
                top = np.argpartition(-v, k)[:k]
                idx, v = idx[top], v[top]
            rows.append(np.full(len(idx), r)); cols.append(idx); vals.append(v)
        self.S = sp.csr_matrix((np.concatenate(vals) if vals else [], (np.concatenate(rows) if rows else [],
                                np.concatenate(cols) if cols else [])), shape=S.shape)
        self.R = R
        self.device = device

    def score(self, u):
        out = (self.R[u.cpu().numpy()] @ self.S).toarray()
        return torch.as_tensor(out, device=self.device, dtype=torch.float32)


class FollowedNewest:
    """Baseline HEURISTIC mạnh (đề tài 1): 'video mới nhất của các kênh user đã theo dõi'.
    điểm = log(1 + số video user đã tương tác ở kênh của item) · C + độ mới của video (thứ hạng ngày đăng).
    Không học tham số — đo xem quy luật đơn giản 'khán giả quay lại xem video mới của KOL quen' mạnh tới đâu."""
    name = "Kênh đã theo dõi → video mới"

    def __init__(self, data, device="cpu"):
        import scipy.sparse as sp
        grp = np.asarray(data.item_group)
        ok = grp[data.tr_i] >= 0
        self.A = sp.csr_matrix((np.ones(int(ok.sum()), np.float32), (data.tr_u[ok], grp[data.tr_i][ok])),
                               shape=(data.n_users, max(1, data.n_groups)))
        self.A.sum_duplicates()
        self.A.data = np.log1p(self.A.data)           # số video đã tương tác ở kênh → log(1+n)
        self.grp = np.where(grp >= 0, grp, 0)
        self.has = (grp >= 0).astype(np.float32)
        pub = pd.to_datetime(data.item_meta["published_at"], utc=True)
        r = pub.rank(method="first").fillna(0).values
        self.rec = torch.as_tensor(r / (r.max() + 1), dtype=torch.float32)   # ∈ [0, 1): mới hơn → cao hơn

    def score(self, u):
        a = self.A[u.cpu().numpy()].toarray()[:, self.grp] * self.has
        return torch.as_tensor(a * 10, dtype=torch.float32) + self.rec[None, :]


class CBF:
    name = "CBF (nội dung)"

    def __init__(self, data, device="cpu"):
        X = torch.as_tensor(data.item_feat, device=device)
        self.X = F.normalize(X, dim=1)
        u = torch.as_tensor(data.tr_u, device=device)
        i = torch.as_tensor(data.tr_i, device=device)
        prof = torch.zeros(data.n_users, X.shape[1], device=device).index_add_(0, u, self.X[i])
        self.P = F.normalize(prof, dim=1)

    def score(self, u):
        return self.P[u.to(self.P.device)] @ self.X.T          # u có thể ở GPU, hồ sơ ở CPU


# ─────────────────────────────────────────────────────────────────────
# BASELINE HUẤN LUYỆN (BPR) — interface: embeddings(train) → (U, I)
# ─────────────────────────────────────────────────────────────────────
class MF(nn.Module):
    name = "BPR-MF"

    def __init__(self, data, d=64):
        super().__init__()
        self.U = nn.Embedding(data.n_users, d)
        self.I = nn.Embedding(data.n_items, d)
        nn.init.normal_(self.U.weight, std=0.1); nn.init.normal_(self.I.weight, std=0.1)

    def embeddings(self, train=False):
        return self.U.weight, self.I.weight


class LightGCN(nn.Module):
    name = "LightGCN"

    def __init__(self, data, d=64, layers=3):
        super().__init__()
        self.nu, self.ni, self.L = data.n_users, data.n_items, layers
        self.U = nn.Embedding(self.nu, d)
        self.I = nn.Embedding(self.ni, d)
        nn.init.normal_(self.U.weight, std=0.1); nn.init.normal_(self.I.weight, std=0.1)
        self.set_graph(data.full_graph())

    def set_graph(self, g):
        dev = self.U.weight.device
        u, i = torch.as_tensor(g.tr_u), torch.as_tensor(g.tr_i)
        self.register_buffer("u", u.to(dev), persistent=False)
        self.register_buffer("i", i.to(dev), persistent=False)
        self.register_buffer("w", sym_norm(u, i, torch.ones(len(u)), self.nu, self.ni).to(dev), persistent=False)
        return self

    def embeddings(self, train=False):
        hu, hi = self.U.weight, self.I.weight
        su, si = hu, hi
        for _ in range(self.L):
            hu, hi = spmm(self.nu, self.u, self.i, self.w, hi), spmm(self.ni, self.i, self.u, self.w, hu)
            su, si = su + hu, si + hi
        return su / (self.L + 1), si / (self.L + 1)


class GraphSAGE(nn.Module):
    name = "GraphSAGE"

    def __init__(self, data, d=64, layers=2):
        super().__init__()
        self.nu, self.ni = data.n_users, data.n_items
        self.U = nn.Embedding(self.nu, d)
        self.I = nn.Embedding(self.ni, d)
        nn.init.normal_(self.U.weight, std=0.1); nn.init.normal_(self.I.weight, std=0.1)
        self.Wu = nn.ModuleList([nn.Linear(2 * d, d) for _ in range(layers)])
        self.Wi = nn.ModuleList([nn.Linear(2 * d, d) for _ in range(layers)])
        self.set_graph(data.full_graph())

    def set_graph(self, g):
        dev = self.U.weight.device
        u, i = torch.as_tensor(g.tr_u), torch.as_tensor(g.tr_i)
        du = torch.bincount(u, minlength=self.nu).float().clamp(min=1)
        di = torch.bincount(i, minlength=self.ni).float().clamp(min=1)
        for n, t in (("u", u), ("i", i), ("wu", 1 / du[u]), ("wi", 1 / di[i])):   # wu/wi: trung bình hàng xóm
            self.register_buffer(n, t.to(dev), persistent=False)
        return self

    def embeddings(self, train=False):
        hu, hi = self.U.weight, self.I.weight
        for l, (Wu, Wi) in enumerate(zip(self.Wu, self.Wi)):
            nu = spmm(self.nu, self.u, self.i, self.wu, hi)
            ni = spmm(self.ni, self.i, self.u, self.wi, hu)
            hu2, hi2 = Wu(torch.cat([hu, nu], 1)), Wi(torch.cat([hi, ni], 1))
            if l < len(self.Wu) - 1:
                hu2, hi2 = F.relu(hu2), F.relu(hi2)
            hu, hi = F.normalize(hu2, dim=1), F.normalize(hi2, dim=1)
        return hu * 4, hi * 4          # nhân hằng số để điểm dot-product đủ biên độ cho BPR


# ─────────────────────────────────────────────────────────────────────
# MÔ HÌNH ĐỀ XUẤT
# ─────────────────────────────────────────────────────────────────────
class DynHeteroGNN(nn.Module):
    def __init__(self, data, d=64, layers=3, use_dynamic=True, use_time=True, use_content=True, use_group=True,
                 use_uu=True, layer_attn=True, id_dropout=0.1, content_head=False, content_dim=64, use_affinity=True,
                 item_bias=True, use_cooc=True, drop_edge_feats=(), name="DynHeteroGNN"):
        super().__init__()
        self.name = name
        self.nu, self.ni, self.L = data.n_users, data.n_items, layers
        self.use_dynamic, self.use_time = use_dynamic, use_time
        self.use_content = use_content and data.item_feat is not None
        self.use_group = use_group and data.item_group is not None and data.n_groups > 0
        self.use_uu = use_uu and data.uu_src is not None
        self.layer_attn, self.id_dropout = layer_attn, id_dropout

        self.U = nn.Embedding(self.nu, d)
        self.I = nn.Embedding(self.ni, d)
        nn.init.normal_(self.U.weight, std=0.1); nn.init.normal_(self.I.weight, std=0.1)
        # đặc trưng item = nội dung tĩnh (nếu use_content) ⊕ độ "nóng" gần đây của đồ thị hiện hành (nếu use_time)
        self._static_feat = np.asarray(data.item_feat, np.float32) if self.use_content else None
        if self.use_content and content_dim and self._static_feat.shape[1] > content_dim:
            # NÉN PCA nội dung (vd 919 chiều CLIP+MiniLM+meta → 64): giảm học thuộc khi chỉ có ~vài chục nghìn mẫu dương
            Xs = torch.as_tensor(self._static_feat)
            Xs = Xs - Xs.mean(0)
            V = _pca_basis(Xs, content_dim)
            Z = (Xs @ V).numpy()
            self._static_feat = ((Z - Z.mean(0)) / (Z.std(0) + 1e-6)).astype(np.float32)
        self.use_dyn_item = use_time and getattr(data, "item_dyn", None) is not None
        feat_dim = (self._static_feat.shape[1] if self.use_content else 0) + \
            (data.item_dyn.shape[1] if self.use_dyn_item else 0)
        self.has_feat = feat_dim > 0
        if self.has_feat:
            self.content = nn.Sequential(nn.Linear(feat_dim, 2 * d), nn.LayerNorm(2 * d), nn.GELU(),
                                         nn.Dropout(0.1), nn.Linear(2 * d, d))
        # (5) ĐẦU LAI NỘI DUNG (hybrid GNN + content-based): điểm += α·⟨hồ sơ nội dung user, nội dung item⟩,
        #     hồ sơ = trung bình nội dung các item đã tương tác, gộp THEO TRỌNG SỐ CẠNH ĐỘNG; nội dung nén PCA → d chiều.
        self.use_hybrid = self.use_content and content_head
        if self.use_hybrid:
            X = torch.as_tensor(np.asarray(data.item_feat, np.float32))
            X = X - X.mean(0)
            V = _pca_basis(X, min(d, X.shape[1]))
            self.register_buffer("xc", F.normalize(X @ V, dim=1))
            # Xuất phát gần CBF có trọng số động (α lớn, phần GNN khởi tạo nhỏ) → GNN học PHẦN CẢI THIỆN so với nội dung
            self.alpha = nn.Parameter(torch.tensor(4.0))                    # softplus(4)≈4.02
            nn.init.normal_(self.U.weight, std=0.01); nn.init.normal_(self.I.weight, std=0.01)
            for mod in (self.content[-1],):
                nn.init.normal_(mod.weight, std=0.01); nn.init.zeros_(mod.bias)
        # đặc trưng cạnh động: chuẩn hoá theo thống kê của đồ thị LÚC HỌC (nếu có), giữ cố định khi đổi đồ thị
        ref = data.fit if getattr(data, "fit", None) is not None else data
        ef0 = torch.as_tensor(ref.edge_feat, dtype=torch.float32)
        self.time_cols = [data.edge_feat_names.index(c) for c in ("log_dt_last", "log_dt_first")]
        # drop_edge_feats: bỏ đặc trưng cạnh (ablation) — vd 'log_likes' (like của comment đo lúc crawl = thông tin tương lai)
        self.other_cols = [k for k in range(ef0.shape[1]) if k not in self.time_cols
                           and data.edge_feat_names[k] not in drop_edge_feats]
        self._feat_names = list(data.edge_feat_names)
        self.ef_mu, self.ef_sd = ef0.mean(0).numpy(), (ef0.std(0) + 1e-6).numpy()
        if self.use_dynamic:
            self.t2v = nn.ModuleList([Time2Vec(8) for _ in self.time_cols]) if use_time else None
            in_dim = len(self.other_cols) + (8 * len(self.time_cols) if use_time else 0)
            self.wnet = nn.Sequential(nn.Linear(in_dim, 32), nn.GELU(), nn.Linear(32, 1))
            nn.init.zeros_(self.wnet[-1].weight); nn.init.constant_(self.wnet[-1].bias, 0.5413)   # softplus=1 lúc đầu
        if self.use_uu:
            self.beta = nn.Parameter(torch.tensor(-1.0))                   # sigmoid(-1)≈0.27
        # cạnh item–kênh
        if self.use_group:
            g = torch.as_tensor(data.item_group)
            keep = g >= 0
            self.ng = data.n_groups
            self.G = nn.Embedding(self.ng, d)
            nn.init.normal_(self.G.weight, std=0.1)
            items = torch.arange(self.ni)[keep]
            gi = g[keep]
            size = torch.bincount(gi, minlength=self.ng).float().clamp(min=1)
            self.register_buffer("gi_item", items); self.register_buffer("gi_grp", gi)
            self.register_buffer("gi_w", 1 / size[gi])
            self.gamma = nn.Parameter(torch.tensor(-1.0))
        self.layer_logits = nn.Parameter(torch.zeros(layers + 1))
        # (6) NHÁNH "KÊNH QUEN × ĐỘ MỚI" (đề tài 1): điểm += a(u, kênh(i)) · g(i) + b(i)
        #     a(u,c) = softplus(c1)·log(1+số video u đã tương tác ở kênh c) + softplus(c2)·exp(−ngày từ lần cuối/30)
        #     g(i) = softplus(MLP(đặc trưng động của video: tuổi, video sắp đăng, độ nóng…)) — cổng độ mới học được
        #     b(i) = MLP(đặc trưng động) — điểm ưu tiên chung (video mới/đang nóng)
        #     Tích vô hướng U·I không biểu diễn được tương tác "kênh đã theo dõi" × "video mới" → thêm tường minh.
        self.use_affinity = use_affinity and data.item_group is not None and data.n_groups > 0 and self.use_dyn_item
        self.ng = data.n_groups
        self.use_bias = item_bias and self.use_dyn_item
        nd = data.item_dyn.shape[1] if self.use_dyn_item else 0
        if self.use_affinity:
            self.aff_c = nn.Parameter(torch.tensor([0.5413, 0.5413]))                  # softplus = 1
            self.gate = nn.Sequential(nn.Linear(nd, 32), nn.GELU(), nn.Linear(32, 1))
            nn.init.zeros_(self.gate[-1].weight); nn.init.constant_(self.gate[-1].bias, 0.5413)
            self.register_buffer("item_grp", torch.as_tensor(data.item_group).long())
        if self.use_bias:
            self.bias = nn.Sequential(nn.Linear(nd, 32), nn.GELU(), nn.Linear(32, 1))
            nn.init.zeros_(self.bias[-1].weight); nn.init.zeros_(self.bias[-1].bias)
        # (7) NHÁNH ĐỒNG KHÁN GIẢ (đề tài 2, ít item): điểm += softplus(s)·Σ_c' r(u,c')·S(c',i)
        #     r = log(1+tương tác) của user với từng KOL, S = cosine đồng khán giả giữa 2 KOL (từ đồ thị hiện hành).
        self.use_cooc = use_cooc and data.item_group is None and self.ni <= 2000
        if self.use_cooc:
            self.cooc_s = nn.Parameter(torch.tensor(0.5413))
        self.set_graph(data.full_graph())

    def set_graph(self, g):
        """Đổi đồ thị lan truyền (lúc học: đồ thị cắt ở T_fit; lúc đánh giá: đồ thị đầy đủ). Buffer không lưu vào
        state_dict (persistent=False) nên lưu/nạp trọng số không phụ thuộc đồ thị."""
        dev = self.U.weight.device
        reg = lambda n, t: self.register_buffer(n, t.to(dev), persistent=False)
        u, i = torch.as_tensor(g.tr_u), torch.as_tensor(g.tr_i)
        reg("u", u); reg("i", i)
        ef = torch.as_tensor(g.edge_feat, dtype=torch.float32)
        reg("ef", (ef - torch.as_tensor(self.ef_mu)) / torch.as_tensor(self.ef_sd))
        reg("warm", torch.as_tensor(g.warm_items, dtype=torch.float32))
        if self.has_feat:
            parts = ([self._static_feat] if self.use_content else []) + \
                    ([np.asarray(g.item_dyn, np.float32)] if self.use_dyn_item else [])
            reg("feat", torch.as_tensor(np.concatenate(parts, axis=1)))
        if self.use_dyn_item:
            reg("dyn", torch.as_tensor(np.asarray(g.item_dyn, np.float32)))
        if self.use_cooc:
            n = torch.as_tensor(np.expm1(g.edge_feat[:, self._feat_names.index("log_count")]), dtype=torch.float32)
            R = torch.zeros(self.nu, self.ni).index_put((u, i), torch.log1p(n.clamp(min=0)), accumulate=True)
            B = (R > 0).float()
            C = B.T @ B
            dg = C.diagonal().clamp(min=1).sqrt()
            S = C / dg[:, None] / dg[None, :]
            S.fill_diagonal_(0)
            reg("cooc_R", R); reg("cooc_S", S)
        if self.use_affinity:
            # gộp cạnh user–video của ĐỒ THỊ HIỆN HÀNH thành cặp (user, kênh): số video, độ gần của lần cuối
            grp = torch.as_tensor(np.asarray(self.item_grp.cpu()))[i]
            ok = grp >= 0
            key = u[ok] * self.ng + grp[ok]
            dt = torch.expm1(torch.as_tensor(g.edge_feat[:, self._feat_names.index("log_dt_last")],
                                             dtype=torch.float32))[ok]
            uk, inv = torch.unique(key, return_inverse=True)
            cnt = torch.zeros(len(uk)).index_add_(0, inv, torch.ones(len(inv)))
            rec = torch.full((len(uk),), 1e9).scatter_reduce(0, inv, dt, reduce="amin")
            reg("ug_u", uk // self.ng); reg("ug_g", uk % self.ng)
            reg("ug_c", torch.log1p(cnt)); reg("ug_r", torch.exp(-rec / 30))
        if not self.use_dynamic:
            reg("w_static", sym_norm(u, i, torch.ones(len(u)), self.nu, self.ni))
        if self.use_uu:
            if g.uu_src is None:
                s = t = torch.zeros(0, dtype=torch.long); w = torch.zeros(0)
            else:
                s, t = torch.as_tensor(g.uu_src), torch.as_tensor(g.uu_dst)
                w = torch.log1p(torch.as_tensor(g.uu_w))
            s2, t2, w2 = torch.cat([s, t]), torch.cat([t, s]), torch.cat([w, w])     # coi là vô hướng
            deg = torch.zeros(self.nu).index_add_(0, t2, w2)
            reg("uu_s", s2); reg("uu_t", t2)
            reg("uu_w", w2 / torch.sqrt(deg[s2].clamp(min=1e-8) * deg[t2].clamp(min=1e-8)))
        return self

    def edge_weights(self):
        if not self.use_dynamic:
            self._raw_w = torch.ones(len(self.u), device=self.u.device)
            return self.w_static
        parts = [self.ef[:, self.other_cols]]
        if self.use_time:
            parts += [t2v(self.ef[:, c]) for t2v, c in zip(self.t2v, self.time_cols)]
        w = F.softplus(self.wnet(torch.cat(parts, 1)).squeeze(1)) + 1e-4
        self._raw_w = w                                     # trọng số thô (dùng cho hồ sơ nội dung của đầu lai)
        return sym_norm(self.u, self.i, w, self.nu, self.ni)

    def item_init(self, train):
        if not self.has_feat:
            return self.I.weight
        if not self.use_content:                                 # chỉ có đặc trưng động → ID đầy đủ + độ nóng
            return self.I.weight + self.content(self.feat)
        idw = self.I.weight * self.warm[:, None]                # item cold-start không có ID embedding
        if train and self.id_dropout > 0:
            idw = idw * (torch.rand(self.ni, 1, device=idw.device) > self.id_dropout).float()
        return self.content(self.feat) + idw

    def embeddings(self, train=False):
        w = self.edge_weights()
        hu, hi = self.U.weight, self.item_init(train)
        hg = self.G.weight if self.use_group else None
        Hu, Hi = [hu], [hi]
        beta = torch.sigmoid(self.beta) if self.use_uu else None
        gamma = torch.sigmoid(self.gamma) if self.use_group else None
        for _ in range(self.L):
            nu = spmm(self.nu, self.u, self.i, w, hi)
            if self.use_uu:
                nu = nu + beta * spmm(self.nu, self.uu_t, self.uu_s, self.uu_w, hu)
            ni = spmm(self.ni, self.i, self.u, w, hu)
            if self.use_group:
                ni = ni + gamma * spmm(self.ni, self.gi_item, self.gi_grp, torch.ones_like(self.gi_w), hg)
                hg = spmm(self.ng, self.gi_grp, self.gi_item, self.gi_w, hi)
            hu, hi = nu, ni
            Hu.append(hu); Hi.append(hi)
        a = torch.softmax(self.layer_logits, 0) if self.layer_attn else torch.full((self.L + 1,), 1 / (self.L + 1),
                                                                                  device=hu.device)
        U = sum(a[k] * Hu[k] for k in range(self.L + 1))
        I = sum(a[k] * Hi[k] for k in range(self.L + 1))
        if self.use_hybrid:
            wr = self._raw_w / torch.zeros(self.nu, device=w.device).index_add_(0, self.u, self._raw_w)[self.u].clamp(min=1e-8)
            prof = F.normalize(spmm(self.nu, self.u, self.i, wr, self.xc), dim=1)
            s = F.softplus(self.alpha)
            U, I = torch.cat([U, s * prof], 1), torch.cat([I, self.xc], 1)     # U·I = điểm GNN + α·cos(nội dung)
        if self.use_affinity:
            # U' = [U, a(u,·)], I' = [I, onehot(kênh(i))·g(i)]  →  U'·I' = U·I + a(u, kênh(i))·g(i)
            c = F.softplus(self.aff_c)
            A = torch.zeros(self.nu, self.ng, device=U.device)
            A = A.index_put((self.ug_u, self.ug_g), c[0] * self.ug_c + c[1] * self.ug_r)
            gi = F.softplus(self.gate(self.dyn)).squeeze(1) * (self.item_grp >= 0).float()
            Ig = torch.zeros(self.ni, self.ng, device=U.device)
            Ig = Ig.index_put((torch.arange(self.ni, device=U.device), self.item_grp.clamp(min=0)), gi)
            U, I = torch.cat([U, A], 1), torch.cat([I, Ig], 1)
        if self.use_cooc:
            U, I = torch.cat([U, F.softplus(self.cooc_s) * self.cooc_R], 1), torch.cat([I, self.cooc_S], 1)
        if self.use_bias:
            U = torch.cat([U, torch.ones(self.nu, 1, device=U.device)], 1)
            I = torch.cat([I, self.bias(self.dyn)], 1)
        return U, I

    @torch.no_grad()
    def weight_response(self, col, grid_raw, mu_sd):
        """Trọng số cạnh (chưa chuẩn hoá bậc) khi thay đổi 1 đặc trưng cạnh, các đặc trưng khác giữ ở trung bình.
        col: tên cột (vd 'log_dt_last'); grid_raw: giá trị gốc; mu_sd: (mean, std) của cột đó."""
        if not self.use_dynamic:
            return None
        names = self._feat_names
        k = names.index(col)
        z = torch.zeros(len(grid_raw), len(names), device=self.ef.device)
        z[:, k] = (torch.as_tensor(grid_raw, dtype=torch.float32, device=self.ef.device) - mu_sd[0]) / mu_sd[1]
        parts = [z[:, self.other_cols]]
        if self.use_time:
            parts += [t2v(z[:, c]) for t2v, c in zip(self.t2v, self.time_cols)]
        return F.softplus(self.wnet(torch.cat(parts, 1)).squeeze(1)).cpu().numpy()

    @torch.no_grad()
    def explain(self):
        """Giá trị học được — đưa vào báo cáo: trọng số tầng, cổng user–user, cổng kênh."""
        out = {"layer_attention": torch.softmax(self.layer_logits, 0).tolist()}
        if self.use_uu:
            out["beta_user_user"] = float(torch.sigmoid(self.beta))
        if self.use_group:
            out["gamma_item_channel"] = float(torch.sigmoid(self.gamma))
        if self.use_hybrid:
            out["alpha_content_head"] = float(F.softplus(self.alpha))
        if self.use_cooc:
            out["cooc_scale"] = float(F.softplus(self.cooc_s))
        if self.use_affinity:
            c = F.softplus(self.aff_c)
            out["affinity_count"], out["affinity_recency"] = float(c[0]), float(c[1])
        return out


def build(name, data, d=64, **kw):
    reg = {"MF": MF, "LightGCN": LightGCN, "GraphSAGE": GraphSAGE}
    return reg[name](data, d=d, **kw) if name in reg else DynHeteroGNN(data, d=d, name=name, **kw)

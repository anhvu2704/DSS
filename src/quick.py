"""
ĐƯỜNG CHẠY NHANH (chữa cháy) — ĐỀ TÀI 1 (TMH-GNN), GỢI Ý KÊNH CHO NGƯỜI XEM.
1 seed · mô hình chính TMH-GNN + 1 baseline nhẹ nhất (BPR-MF) → bảng kết quả + dữ liệu cho web demo.

TMH-GNN gợi ý VIDEO; gợi ý KÊNH = gộp điểm các video CHƯA XEM của kênh đó: điểm kênh = max điểm video
(không train lại, cùng mô hình). Đánh giá ở cả hai mức: video (như notebook 02) và kênh:
  · "Kênh"     : xếp hạng mọi kênh, đáp án = kênh người đó tương tác trong 30 ngày test (gồm cả kênh quen)
  · "Kênh mới" : bỏ kênh người đó đã từng tương tác trước T_test → khả năng KHÁM PHÁ kênh mới (khó hơn nhiều)

    python -m src.quick                          # chạy toàn bộ (máy hoặc Colab; tự dùng GPU nếu có)
    python -m src.quick --subset 15 --epochs 3   # chạy thử nhanh trên 15 kênh
    BIGGDATA_OUT=<scratch>/out python -m src.quick --subset 15   # luôn đặt khi chạy thử để không ghi đè outputs/ thật

Khác notebook 01–02: không EDA, không ablation, không baseline khác, không tải thumbnail (chỉ đọc work/video_emb.npz có
sẵn), 1 seed. Nếu đã có work/prepared/topic1.pkl (notebook 01) thì nạp luôn — dựng dữ liệu là bước tốn thời gian nhất.

Ra:  outputs/quick/{results.csv, tmh_gnn.pt, bpr_mf.pt, summary.json}  và  <ROOT>/demo/data.js (web demo đọc file này).
"""
import argparse
import json
import os
import time

import numpy as np
import pandas as pd
import torch

from . import __version__
from . import models as M
from .metrics import count_params, evaluate
from .paths import ROOT, out_dir
from .train import fit, scorer

N_CAND = 60          # số kênh ứng viên GNN đưa cho lớp AHP rerank trên web
SHOW_K = 10          # số kênh hiển thị


def get_data(subset=0, log=print):
    """Nạp RecData đề tài 1 đã chuẩn bị; chưa có thì dựng từ tương tác (làm sạch → đồ thị T_fit/T_val/T_test) rồi lưu."""
    from .recsys_data import load_prepared, prepare_videos, save_prepared
    name = "topic1" if not subset else f"topic1_sub{subset}"
    try:
        return load_prepared(name, log=log)
    except FileNotFoundError:
        log(f"ℹ️  chưa có work/prepared/{name}.pkl → dựng từ work/interactions (lần đầu, vài phút; lần sau nạp ngay)")
    from .content import EMB_PATH, video_item_features
    from .data_build import clean_interactions, load_interactions, load_videos
    t0 = time.time()
    inter = load_interactions(["rid", "kind", "video_id", "channel_id", "user_id", "ts", "likes", "target_user",
                               "crawled_at"])
    videos = load_videos()
    inter, _ = clean_interactions(inter, videos, log=log)
    if subset:
        keep = np.random.default_rng(0).choice(inter["channel_id"].unique(), subset, replace=False)
        inter = inter[inter["channel_id"].isin(keep)].reset_index(drop=True)
    if not os.path.exists(EMB_PATH):
        raise FileNotFoundError(f"Thiếu {EMB_PATH} — chạy notebook 01 mục 4 một lần để tính embedding thumbnail/tiêu đề")
    z = np.load(EMB_PATH, allow_pickle=True)
    emb = {k: z[k] for k in ("ids", "clip", "text", "ok")}
    log(f"   {len(inter):,} tương tác | {inter.user_id.nunique():,} user | {inter.video_id.nunique():,} video "
        f"({time.time() - t0:.0f}s)")
    d = prepare_videos(inter, videos, item_feat_fn=lambda dd: video_item_features(dd, emb))
    del inter
    save_prepared(d, name, log=log)
    log(f"   dựng xong dữ liệu ({time.time() - t0:.0f}s)")
    return d


# ─────────────────────────────────────────────────────────────────────
# GỢI Ý KÊNH: gộp điểm video → điểm kênh
# ─────────────────────────────────────────────────────────────────────
def _known_channels(td):
    """known[u, c] = user u đã tương tác với kênh c trước T_test."""
    ok = td.item_group[td.tr_i] >= 0
    known = np.zeros((td.n_users, td.n_groups), bool)
    known[td.tr_u[ok], td.item_group[td.tr_i[ok]]] = True
    return known


def channel_scores(S, grp, n_ch):
    """S (B, n_items) điểm video (video đã xem = −inf) → (B, n_ch) điểm kênh = max điểm video còn lại của kênh."""
    Sc = torch.full((S.shape[0], n_ch), -float("inf"), device=S.device)
    return Sc.scatter_reduce_(1, grp.clamp(min=0).expand(S.shape[0], -1), S.masked_fill(grp < 0, -float("inf")), "amax")


def _batch_video_scores(sf, ub, seen, dev):
    with torch.no_grad():
        S = sf(torch.as_tensor(ub, device=dev)).float().to(dev).clone()
    rows = np.concatenate([np.full(len(seen[u]), r) for r, u in enumerate(ub)])
    cols = np.concatenate([seen[u] for u in ub])
    if len(rows):
        S[torch.as_tensor(rows, device=dev), torch.as_tensor(cols, device=dev)] = -float("inf")
    return S


def _rank_metrics(S, P, Ks):
    """S (B, C) điểm, P (B, C) bool đáp án → dict tổng (theo user có ≥1 đáp án) + số user."""
    ok = P.sum(1) > 0
    S, P = S[ok], P[ok]
    if not len(S):
        return {}, 0
    npos = P.sum(1).float()
    order = S.argsort(1, descending=True)
    hit = P.gather(1, order).float()
    disc = 1.0 / torch.log2(torch.arange(2, S.shape[1] + 2, device=S.device).float())
    out = {}
    for k in Ks:
        k = min(k, S.shape[1])
        out[f"Recall@{k}"] = (hit[:, :k].sum(1) / npos).sum().item()
        idcg = disc.cumsum(0)[(npos.clamp(max=k) - 1).long()]
        out[f"NDCG@{k}"] = ((hit[:, :k] * disc[:k]).sum(1) / idcg).sum().item()
    out["MRR"] = (1.0 / (hit.argmax(1).float() + 1)).sum().item()
    return out, int(len(S))


def channel_eval(model, td, dev, Ks=(5, 10), batch=512, max_users=20000):
    """Chấm điểm ở mức KÊNH trên tập test (xem docstring đầu file). Trả về dict chỉ số 'Kênh …' và 'Kênh mới …'."""
    sf = scorer(model, dev)
    grp = torch.as_tensor(td.item_group, device=dev).long().unsqueeze(0)
    n_ch = td.n_groups
    seen, known = td.seen_lists(), _known_channels(td)
    users, pos = td.test_users[:max_users], td.test_pos[:max_users]
    acc = {"all": {}, "new": {}}
    cnt = {"all": 0, "new": 0}
    for b0 in range(0, len(users), batch):
        ub = users[b0:b0 + batch]
        Sc = channel_scores(_batch_video_scores(sf, ub, seen, dev), grp, n_ch)
        P = torch.zeros(len(ub), n_ch, dtype=torch.bool, device=dev)
        for r in range(len(ub)):
            g = td.item_group[pos[b0 + r]]
            P[r, torch.as_tensor(np.unique(g[g >= 0]), device=dev)] = True
        kn = torch.as_tensor(known[ub], device=dev)
        for mode, S, PP in (("all", Sc, P & torch.isfinite(Sc)),
                            ("new", Sc.masked_fill(kn, -float("inf")), P & ~kn & torch.isfinite(Sc.masked_fill(kn, -float("inf"))))):
            m, n = _rank_metrics(S, PP, Ks)
            for k, v in m.items():
                acc[mode][k] = acc[mode].get(k, 0.0) + v
            cnt[mode] += n
    res = {}
    for mode, pre in (("all", "Kênh"), ("new", "Kênh mới")):
        for k, v in acc[mode].items():
            res[f"{pre} {k}"] = v / max(1, cnt[mode])
        res[f"{pre} · số user chấm"] = cnt[mode]
    return res


def train_eval(data, device, seed=0, epochs=20, d=64, log=print):
    """Huấn luyện TMH-GNN + BPR-MF (1 seed, cùng giao thức cửa sổ kế tiếp), chấm TEST (video + kênh) trên đồ thị T_test."""
    td = data.test_view
    seen = td.seen_lists()
    ev = dict(Ks=(10, 20), device=device, cold_mask=~td.warm_items, item_group=td.item_group)
    specs = [("TMH-GNN", lambda: M.DynHeteroGNN(data, d=d, name="TMH-GNN"), dict(epochs=epochs, patience=3), "Đề xuất"),
             ("BPR-MF", lambda: M.MF(data, d=d), dict(epochs=min(epochs, 15), patience=2), "Baseline")]
    rows, models, hists, curves = [], {}, {}, {}
    for name, make, kw, group in specs:
        log(f"\n▶ {name}")
        t0 = time.time()
        model, h = fit(make(), data, device=device, seed=seed, log=log, batch=4096, lr=1e-3, **kw)
        train_s = time.time() - t0
        if hasattr(model, "set_graph"):
            model.set_graph(td.full_graph())               # chấm test trên đồ thị làm mới tại T_test
        r = evaluate(scorer(model, device), td.test_users, td.test_pos, seen, td.n_items, **ev)
        curves[name] = [float(x) for x in r.pop("recall_curve")]
        r.pop("n_users", None)
        rc = channel_eval(model, td, device)
        rows.append({"Mô hình": name, "Nhóm": group, **{k: float(v) for k, v in r.items()}, **rc,
                     "params": count_params(model)[0], "train_s": train_s, "val_best": max(x.get("val_recall", 0) for x in h)})
        hists[name], models[name] = h, model
        log(f"   video: Recall@20 {r['Recall@20']:.4f} NDCG@20 {r['NDCG@20']:.4f} AUC {r['AUC']:.4f} | "
            f"kênh: Recall@5 {rc.get('Kênh Recall@5', float('nan')):.4f} @10 {rc.get('Kênh Recall@10', float('nan')):.4f} | "
            f"kênh mới: Recall@10 {rc.get('Kênh mới Recall@10', float('nan')):.4f}  ({train_s:.0f}s)")
    return pd.DataFrame(rows), models, hists, curves


# ─────────────────────────────────────────────────────────────────────
# XUẤT DỮ LIỆU CHO WEB DEMO
# ─────────────────────────────────────────────────────────────────────
def _z(x):
    return (x - x.mean()) / (x.std() + 1e-9)


def export_demo(data, models, table, hists, curves, seed=0, n_users=300, path=None, subset=0, log=print):
    """Ghi demo/data.js: số liệu + n_users người xem ngẫu nhiên của tập test (kênh đã xem nhiều nhất, top-60 kênh ứng viên
    của TMH-GNN kèm điểm + video khiến kênh được chọn, top-10 BPR-MF, kênh thật sự tương tác trong 30 ngày test).
    Web chạy tại chỗ, không cần torch / dữ liệu gốc. ID người xem được ẩn danh (chỉ hiện số thứ tự)."""
    from .data_build import load_channels
    td = data.test_view
    dev = next(models["TMH-GNN"].parameters()).device
    seen, known = td.seen_lists(), _known_channels(td)
    n_ch = td.n_groups
    grp = torch.as_tensor(td.item_group, device=dev).long().unsqueeze(0)
    meta = td.item_meta

    # kênh: thông tin + đặc trưng cho AHP (độ mới = video mới nhất của kênh, độ nóng = max độ nóng video)
    chans = load_channels().set_index("channel_id").reindex(data.extra["channel_ids"])
    age = ((td.T_ref - pd.to_datetime(meta["published_at"], utc=True)).dt.total_seconds() / 86400).values
    g = td.item_group
    ch_age, ch_hot, ch_nv = np.full(n_ch, np.nan), np.full(n_ch, -9.0), np.zeros(n_ch, int)
    for c in range(n_ch):
        m = (g == c) & (age >= 0)                        # video đã đăng tính tới T_test
        ch_nv[c] = int(m.sum())
        if m.any():
            ch_age[c] = np.nanmin(age[m])
        allm = g == c
        if allm.any():
            ch_hot[c] = td.item_dyn[allm, 1].max()
    fresh = _z(-np.log1p(np.nan_to_num(ch_age, nan=np.nanmax(ch_age))))
    hot = _z(ch_hot)
    channels = []
    for c in range(n_ch):
        r = chans.iloc[c]
        th = str(r.get("thumbnail") or "")
        channels.append({"n": str(r.get("name") or r.get("title") or "?"), "g": str(r.get("genre") or "?"),
                         "s": int(r["subscribers"]) if pd.notna(r.get("subscribers")) else 0,
                         "h": str(r.get("handle") or ""), "th": th.replace("=s800", "=s120"),
                         "id": str(data.extra["channel_ids"][c]), "nv": int(ch_nv[c]),
                         "age": None if np.isnan(ch_age[c]) else round(float(ch_age[c]), 1),
                         "fr": round(float(fresh[c]), 3), "hot": round(float(hot[c]), 3)})
    genres = sorted({c["g"] for c in channels})
    for c in channels:
        c["gi"] = genres.index(c["g"])

    rng = np.random.default_rng(seed)
    elig = [j for j in range(len(td.test_users)) if len(seen[int(td.test_users[j])]) >= 3 and len(td.test_pos[j])
            and (td.item_group[td.test_pos[j]] >= 0).any()]
    pick = np.sort(rng.choice(elig, min(n_users, len(elig)), replace=False))
    users = td.test_users[pick].astype(int)

    # lịch sử theo kênh: số video đã tương tác + số ngày kể từ lần gần nhất
    kc, kd = td.edge_feat_names.index("log_count"), td.edge_feat_names.index("log_dt_last")
    order = np.argsort(td.tr_u, kind="stable")
    su = td.tr_u[order]
    starts = np.searchsorted(su, np.arange(td.n_users + 1))

    def models_top(model):
        sf = scorer(model, dev)
        res = []
        for b0 in range(0, len(users), 256):
            ub = users[b0:b0 + 256]
            S = _batch_video_scores(sf, ub, seen, dev)
            best_val, best_vid = [], []
            Sg = S.clone()
            Sc = channel_scores(S, grp, n_ch)
            # video "đại diện" của kênh = video có điểm cao nhất trong kênh
            for r in range(len(ub)):
                tv, ti = Sg[r].topk(2000)
                vids = {}
                for v, i in zip(tv.tolist(), ti.tolist()):
                    c = int(g[i])
                    if c >= 0 and c not in vids:
                        vids[c] = i
                res.append((Sc[r].cpu().numpy(), vids))
        return res

    log("   chấm điểm kênh cho người xem mẫu …")
    tm_res, mf_res = models_top(models["TMH-GNN"]), models_top(models["BPR-MF"])
    used_v, out_users = set(), []
    for r, u in enumerate(users):
        sc, vids = tm_res[r]
        top = np.argsort(-sc)[:N_CAND]
        top = top[np.isfinite(sc[top])]
        rel = sc[top]
        rel = ((rel - rel.mean()) / (rel.std() + 1e-9)).round(3)
        bv = [int(vids.get(int(c), -1)) for c in top]
        used_v.update(v for v in bv if v >= 0)
        msc = mf_res[r][0]
        mtop = np.argsort(-msc)[:N_CAND]
        mtop = mtop[np.isfinite(msc[mtop])]
        e = order[starts[u]:starts[u + 1]]
        hist = {}
        for x in e:
            c = int(g[td.tr_i[x]])
            if c < 0:
                continue
            h = hist.setdefault(c, [0, 1e9])
            h[0] += 1
            h[1] = min(h[1], float(np.expm1(td.edge_feat[x, kd])))
        hist = sorted(hist.items(), key=lambda kv: -kv[1][0])[:8]
        tg = np.unique(td.item_group[td.test_pos[pick[r]]])
        tg = tg[tg >= 0]
        out_users.append({"hist": [[c, v[0], int(round(v[1]))] for c, v in hist], "n_ch": int(known[u].sum()),
                          "truth": [int(c) for c in tg], "cand": [int(c) for c in top], "rel": [float(x) for x in rel],
                          "bv": bv, "mf": [int(c) for c in mtop]})
    vid_ids = sorted(used_v)
    remap = {i: k for k, i in enumerate(vid_ids)}
    for o in out_users:
        o["bv"] = [remap.get(v, -1) for v in o["bv"]]
    videos = []
    for i in vid_ids:
        m = meta.iloc[i]
        videos.append({"id": str(td.item_ids[i]), "t": str(m.get("title", "") or "")[:140],
                       "age": None if np.isnan(age[i]) else round(float(max(age[i], 0)), 1), "new": bool(not td.warm_items[i])})
    # đánh dấu kênh đã quen của từng user (để web phân biệt "kênh mới")
    for o, u in zip(out_users, users):
        o["known"] = [int(c) for c in np.where(known[u])[0]]

    tm = models["TMH-GNN"]
    decay = None
    try:
        k = td.edge_feat_names.index("log_dt_last")
        days = [0, 1, 3, 7, 14, 30, 60, 90, 180, 365, 730]
        decay = {"days": days, "w": [round(float(x), 4) for x in tm.weight_response("log_dt_last", np.log1p(days), (tm.ef_mu[k], tm.ef_sd[k]))]}
    except Exception as e:
        log(f"   (không tính được đường trọng số theo độ mới: {e})")
    try:
        explain = tm.explain()
    except Exception:
        explain = {}
    demo = {"meta": {"version": __version__, "seed": seed, "T_test": str(td.T_ref.date()), "T_end": str(td.T_end.date()),
                     "n_users_eval": int(len(td.test_users)), "n_items": int(td.n_items), "n_channels": int(n_ch),
                     "n_demo_users": len(out_users), "generated": time.strftime("%Y-%m-%d %H:%M"), "subset": bool(subset)},
            "genres": genres, "channels": channels, "videos": videos,
            "metrics": json.loads(table.to_json(orient="records", force_ascii=False)), "curves": curves,
            "history": {k: [{"epoch": x["epoch"], "val": x.get("val_recall")} for x in h] for k, h in hists.items()},
            "decay": decay, "explain": explain, "users": out_users}
    path = path or os.path.join(ROOT, "demo", "data.js")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("window.DEMO = " + json.dumps(demo, ensure_ascii=False, separators=(",", ":"), default=float) + ";\n")
    log(f"🌐 web demo: {path} ({os.path.getsize(path) / 1024:.0f} KB, {len(out_users)} người xem, {n_ch} kênh)")
    return path


def main(argv=None, log=print):
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", type=int, default=int(os.environ.get("BIGGDATA_SUBSET", "0")))
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--users", type=int, default=300, help="số người xem đưa vào web demo")
    ap.add_argument("--demo-path", default=None)
    ap.add_argument("--device", default=None)
    a = ap.parse_args(argv)
    device = a.device or ("cuda" if torch.cuda.is_available() else "cpu")
    log(f"src {__version__} | ROOT = {ROOT} | device = {device}"
        + (f" ({torch.cuda.get_device_name(0)})" if device == "cuda" else ""))
    t0 = time.time()
    data = get_data(a.subset, log=log)
    table, models, hists, curves = train_eval(data, device, a.seed, a.epochs, log=log)
    qd = out_dir("quick")
    table.to_csv(os.path.join(qd, "results.csv"), index=False)
    torch.save(models["TMH-GNN"].state_dict(), os.path.join(qd, "tmh_gnn.pt"))
    torch.save(models["BPR-MF"].state_dict(), os.path.join(qd, "bpr_mf.pt"))
    export_demo(data, models, table, hists, curves, seed=a.seed, n_users=a.users, path=a.demo_path, subset=a.subset, log=log)
    with open(os.path.join(qd, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"version": __version__, "seed": a.seed, "device": device, "total_s": time.time() - t0,
                   "results": json.loads(table.to_json(orient="records"))}, f, ensure_ascii=False, indent=1)
    log(f"\n✅ xong sau {time.time() - t0:.0f}s")
    cols = [c for c in ["Mô hình", "Kênh Recall@5", "Kênh Recall@10", "Kênh NDCG@10", "Kênh mới Recall@10", "Recall@20", "AUC",
                        "params", "train_s"] if c in table]
    log(table[cols].round(4).to_string(index=False))
    return table


if __name__ == "__main__":
    main()

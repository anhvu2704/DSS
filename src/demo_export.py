"""
XUẤT DỮ LIỆU CHO WEB DEMO (demo/data.js) — gợi ý VIDEO + đa dạng hoá KÊNH bằng AHP.

Lấy mô hình TỐT NHẤT (chọn theo val) trong outputs/topic1: trọng số tmh_gnn.pt, bảng results/curves/histories,
diversity_tradeoff.csv, ahp_rerank.csv. Không huấn luyện lại.

    python -m src.demo_export                      # cần work/prepared/topic1.pkl KHỚP với tmh_gnn.pt
    python -m src.demo_export --retrain --subset 15 --epochs 3   # xem thử nhanh: tự huấn luyện mô hình nhỏ (chỉ để thử giao diện)

Với mỗi người xem mẫu, xuất "ứng viên" = top-50 video của GNN ∪ 5 video điểm cao nhất của MỖI kênh (đúng như
rerank_ahp(pool_per_channel=5)). Web tự chạy lại AHP + phạt trùng kênh theo thanh trượt, nên đổi trọng số là danh sách
đổi ngay mà không cần Python.

Khớp checkpoint ↔ dữ liệu: tmh_gnn.pt gắn với số user/video/kênh của file prepared lúc huấn luyện. Nếu lệch, script báo rõ
và dừng (không đoán).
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
from .paths import OUT, ROOT
from .train import scorer

POOL_TOP, POOL_PER_CH, K = 50, 5, 20


def _z(x):
    return (x - x.mean()) / (x.std() + 1e-9)


def _records(df):
    return json.loads(df.to_json(orient="records", force_ascii=False))


def load_outputs(out):
    """Đọc bảng kết quả của lần chạy tốt nhất. Thiếu file nào thì bỏ qua file đó."""
    r = {}
    p = lambda n: os.path.join(out, n)
    if os.path.exists(p("results.csv")):
        t = pd.read_csv(p("results.csv"))
        r["explain"] = {}
        if "giải thích" in t:
            ex = t.loc[t["Nhóm"] == "Đề xuất", "giải thích"].dropna()
            if len(ex):
                try:
                    r["explain"] = json.loads(ex.iloc[0])
                except Exception:
                    pass
            t = t.drop(columns=["giải thích"])
        r["results"] = _records(t)
        prop = t[t["Nhóm"] == "Đề xuất"]
        if len(prop):                                              # mô hình tốt nhất = val cao nhất (không dùng test)
            b = prop.sort_values("val_best", ascending=False).iloc[0]
            r["best"] = {"name": b["Mô hình"], "val": float(b["val_best"]), "recall20": float(b["Recall@20"]),
                         "seeds": int(b.get("seeds", 1))}
    for key, f in (("curves", "curves.json"), ("history", "histories.json")):
        if os.path.exists(p(f)):
            r[key] = json.load(open(p(f), encoding="utf-8"))
    for key, f in (("diversity", "diversity_tradeoff.csv"), ("ahp", "ahp_rerank.csv"), ("params", "params.csv")):
        if os.path.exists(p(f)):
            r[key] = _records(pd.read_csv(p(f)))
    return r


def load_model(data, ckpt, name="TMH-GNN"):
    """Dựng TMH-GNN và nạp trọng số; kiểm tra kích thước trước để báo lỗi dễ hiểu."""
    sd = torch.load(ckpt, map_location="cpu")
    nu, ni, ng = sd["U.weight"].shape[0], sd["I.weight"].shape[0], sd["G.weight"].shape[0] if "G.weight" in sd else 0
    if (nu, ni) != (data.n_users, data.n_items) or (ng and ng != data.n_groups):
        raise RuntimeError(
            f"Checkpoint {os.path.basename(ckpt)} được huấn luyện trên {nu:,} user / {ni:,} video / {ng} kênh, nhưng "
            f"work/prepared hiện có {data.n_users:,} user / {data.n_items:,} video / {data.n_groups} kênh.\n"
            "→ Đặt file work/prepared/topic1.pkl của MÁY ĐÃ HUẤN LUYỆN (cùng dữ liệu) vào Drive rồi chạy lại; "
            "hoặc dùng --retrain để huấn luyện nhanh một mô hình khác (chỉ để xem thử).")
    m = M.DynHeteroGNN(data, d=sd["U.weight"].shape[1], name=name)
    m.load_state_dict(sd, strict=True)
    return m.eval()


def export(data, model, outs, n_users=300, seed=0, path=None, source="", log=print):
    td = data.test_view
    model.set_graph(td.full_graph())
    sf = scorer(model, "cpu")
    seen = td.seen_lists()
    meta = td.item_meta
    grp = td.item_group
    n_ch = td.n_groups

    # đặc trưng video dùng cho AHP — GIỐNG HỆT rerank_ahp trong src/ahp.py
    age = ((td.T_ref - pd.to_datetime(meta["published_at"], utc=True)).dt.total_seconds() / 86400).clip(lower=0)
    fresh = _z(-np.log1p(age.fillna(age.max()).values))
    hot = _z(td.item_dyn[:, 1])
    age_v = age.values

    from .data_build import load_channels
    ch = load_channels().set_index("channel_id").reindex(data.extra["channel_ids"])
    genres = [str(g) for g in ch["genre"].fillna("?")]
    channels = [{"n": str(ch["name"].iloc[c] if pd.notna(ch["name"].iloc[c]) else ch["title"].iloc[c]), "g": genres[c],
                 "th": str(ch["thumbnail"].iloc[c] or "").replace("=s800", "=s120"),
                 "s": int(ch["subscribers"].iloc[c]) if pd.notna(ch["subscribers"].iloc[c]) else 0} for c in range(n_ch)]

    rng = np.random.default_rng(seed)
    elig = [j for j in range(len(td.test_users)) if len(seen[int(td.test_users[j])]) >= 3 and len(td.test_pos[j])]
    pick = np.sort(rng.choice(elig, min(n_users, len(elig)), replace=False))
    users = td.test_users[pick].astype(int)

    kd = td.edge_feat_names.index("log_dt_last")
    order = np.argsort(td.tr_u, kind="stable")
    su = td.tr_u[order]
    starts = np.searchsorted(su, np.arange(td.n_users + 1))
    by_ch = [torch.as_tensor(np.where(grp == c)[0]) for c in range(n_ch)]
    by_ch = [x for x in by_ch if len(x)]

    out_users, used = [], set()
    for b0 in range(0, len(users), 128):
        ub = users[b0:b0 + 128]
        with torch.no_grad():
            S = sf(torch.as_tensor(ub)).float().clone()
        for r, u in enumerate(ub):
            S[r, torch.as_tensor(seen[u])] = -float("inf")
        top = S.topk(POOL_TOP, dim=1).indices
        extra = torch.cat([its[S[:, its].topk(min(POOL_PER_CH, len(its)), dim=1).indices] for its in by_ch], 1)
        for r, u in enumerate(ub):
            c = np.unique(np.concatenate([top[r].numpy(), extra[r].numpy()]))
            sc = S[r, torch.as_tensor(c)].numpy()
            ok = np.isfinite(sc)
            c, sc = c[ok], sc[ok]
            o = np.argsort(-sc)
            c, sc = c[o], sc[o]
            e = order[starts[u]:starts[u + 1]]
            e = e[np.argsort(td.edge_feat[e, kd])][:6]                       # video tương tác gần nhất
            hist = [int(td.tr_i[x]) for x in e]
            full = [int(i) for i in td.test_pos[pick[b0 + r]]]
            fs = set(full)
            hit = [int(i) for i in c if int(i) in fs]                   # video trong tập ứng viên mà người này thật sự xem tiếp
            truth = (hit + [i for i in full if i not in set(hit)])[:40]  # để hiển thị: ưu tiên video đã trúng
            used.update(c.tolist()); used.update(hist); used.update(truth)
            out_users.append({"n_seen": int(len(seen[u])), "n_ch": int(len(set(grp[seen[u]][grp[seen[u]] >= 0].tolist()))),
                              "hist": hist, "truth": truth, "hit": hit, "n_truth": int(len(full)),
                              "cand": [int(i) for i in c], "sc": [round(float(x), 3) for x in sc]})
    ids = sorted(used)
    remap = {i: k for k, i in enumerate(ids)}
    for o in out_users:
        for k in ("hist", "truth", "hit", "cand"):
            o[k] = [remap[i] for i in o[k]]
    videos = []
    for i in ids:
        m = meta.iloc[i]
        videos.append({"id": str(td.item_ids[i]), "t": str(m.get("title", "") or "")[:150], "c": int(grp[i]),
                       "age": round(float(age_v[i]), 1) if np.isfinite(age_v[i]) else None, "new": bool(not td.warm_items[i]),
                       "fr": round(float(fresh[i]), 3), "hot": round(float(hot[i]), 3)})

    decay = None
    try:
        days = [0, 1, 3, 7, 14, 30, 60, 90, 180, 365, 730]
        k = td.edge_feat_names.index("log_dt_last")
        decay = {"days": days, "w": [round(float(x), 4) for x in
                                     model.weight_response("log_dt_last", np.log1p(days), (model.ef_mu[k], model.ef_sd[k]))]}
    except Exception as ex:
        log(f"   (không tính được đường trọng số theo độ mới: {ex})")
    try:
        explain = model.explain()
    except Exception:
        explain = outs.get("explain", {})
    demo = {"meta": {"version": __version__, "generated": time.strftime("%Y-%m-%d %H:%M"), "source": source,
                     "T_test": str(td.T_ref.date()), "T_end": str(td.T_end.date()), "n_users": int(td.n_users),
                     "n_items": int(td.n_items), "n_channels": int(n_ch), "n_demo_users": len(out_users),
                     "K": K, "pool_top": POOL_TOP, "pool_per_channel": POOL_PER_CH},
            "channels": channels, "videos": videos, "users": out_users, "decay": decay, "explain": explain,
            **{k: v for k, v in outs.items() if k != "explain"}}
    path = path or os.path.join(ROOT, "demo", "data.js")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("window.DEMO = " + json.dumps(demo, ensure_ascii=False, separators=(",", ":"), default=float) + ";\n")
    log(f"🌐 {path} ({os.path.getsize(path) / 1024:.0f} KB · {len(out_users)} người xem · {len(videos)} video · {n_ch} kênh)")
    return path


def main(argv=None, log=print):
    ap = argparse.ArgumentParser()
    ap.add_argument("--outputs", default=os.path.join(OUT, "topic1"))
    ap.add_argument("--ckpt", default=None)
    ap.add_argument("--prepared", default="topic1")
    ap.add_argument("--users", type=int, default=300)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--demo-path", default=None)
    ap.add_argument("--retrain", action="store_true", help="huấn luyện nhanh 1 mô hình (xem thử) thay vì nạp checkpoint")
    ap.add_argument("--subset", type=int, default=0)
    ap.add_argument("--epochs", type=int, default=3)
    a = ap.parse_args(argv)
    outs = load_outputs(a.outputs)
    if "best" in outs:
        b = outs["best"]
        log(f"🏆 mô hình tốt nhất trong {a.outputs}: {b['name']} (val Recall@20 {b['val']:.4f}, test Recall@20 {b['recall20']:.4f}, {b['seeds']} seed)")
    if a.retrain:
        from . import quick
        data = quick.get_data(a.subset, log=log)
        _, models, _, _ = quick.train_eval(data, "cpu", a.seed, a.epochs, log=log)
        model = models["TMH-GNN"]
        source = f"xem thử: huấn luyện nhanh {a.epochs} epoch" + (f" trên {a.subset} kênh" if a.subset else "")
    else:
        from .recsys_data import load_prepared
        data = load_prepared(a.prepared, log=log)
        model = load_model(data, a.ckpt or os.path.join(a.outputs, "tmh_gnn.pt"))
        source = "checkpoint tốt nhất trong outputs/topic1"
    return export(data, model, outs, a.users, a.seed, a.demo_path, source, log)


if __name__ == "__main__":
    main()

"""
Chạy bộ thí nghiệm: baseline + mô hình đề xuất + ablation, nhiều seed → bảng kết quả (TB ± độ lệch), lịch sử
huấn luyện, số tham số, thời gian. Lưu CSV/JSON vào outputs/<topic>/.
"""
import hashlib
import json
import os
import time

import numpy as np
import pandas as pd
import torch

from . import __version__
from . import models as M
from .metrics import count_params, evaluate
from .train import fit, scorer


def _cache_path(out, k, name):
    return os.path.join(out, "_cache", f"{k:02d}_{hashlib.md5(name.encode('utf8')).hexdigest()[:8]}")


def run(data, specs, out, device="cpu", seeds=(0,), fit_kw=None, eval_Ks=(10, 20), cold=False, resume=True, log=print):
    """specs: list dict(name, kind='static'|'train', make=callable(data, seed)→model, group='Baseline'|'Đề xuất'|'Ablation').
    Trả về (bảng kết quả, histories, best_models, curves).

    - TEST chấm trên `data.test_view` (đồ thị làm mới tại T_test); baseline tĩnh dựng từ view này, mô hình huấn luyện
      chỉ `set_graph` sang đồ thị đó (không học lại).
    - Mô hình "tốt nhất" (cho AHP/giải thích) chọn theo Recall VAL, không theo test.
    - resume=True: mỗi spec lưu kết quả vào <out>/_cache; chạy lại chỉ tính spec mới/đổi (khớp phiên bản code, seed,
      tham số huấn luyện). Colab ngắt giữa chừng hoặc muốn thêm seed cho 1 ablation → không mất/chạy lại phần đã xong.
      Xoá <out>/_cache để chạy lại từ đầu. Chỉ trọng số nhóm 'Đề xuất' được lưu (~150MB); nhóm khác trả None."""
    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(out, "_cache"), exist_ok=True)
    fit_kw = fit_kw or {}
    td = getattr(data, "test_view", None) or data
    seen = td.seen_lists()
    ev = dict(Ks=eval_Ks, device=device, cold_mask=(~td.warm_items) if cold else None,
              item_group=td.item_group if cold else None)
    rows, hists, best_models, curves = [], {}, {}, {}
    for k, sp in enumerate(specs):
        name = sp["name"]
        seeds_sp = tuple(sp.get("seeds", seeds)) if sp["kind"] == "train" else (0,)
        fkw = {**fit_kw, **sp.get("fit_kw", {})}
        sig = {"v": __version__, "seeds": list(seeds_sp), "fit": fkw, "Ks": list(eval_Ks), "cold": bool(cold),
               "n_users": int(data.n_users), "n_items": int(data.n_items)}
        cp = _cache_path(out, k, name)
        if resume and os.path.exists(cp + ".json"):
            try:
                with open(cp + ".json", encoding="utf-8") as f:
                    c = json.load(f)
                if c.get("sig") == json.loads(json.dumps(sig)):
                    bm = None
                    if os.path.exists(cp + ".pt"):
                        bm = sp["make"](data, 0)
                        bm.load_state_dict(torch.load(cp + ".pt", map_location="cpu"), strict=False)
                        bm = bm.to(device)
                        if hasattr(bm, "set_graph"):
                            bm.set_graph(td.full_graph())
                        bm.eval()
                    rows.append(c["row"]); curves[name] = c["curve"]
                    if c.get("hist"):
                        hists[name] = c["hist"]
                    best_models[name] = bm
                    log(f"\n▶ {name}  (dùng kết quả đã lưu — bỏ qua)")
                    continue
            except Exception as e:                     # cache hỏng → chạy lại spec này
                log(f"   (cache lỗi {type(e).__name__}: chạy lại)")
        log(f"\n▶ {name}")
        runs = []
        for s in seeds_sp:
            t0 = time.time()
            if sp["kind"] == "train":
                model = sp["make"](data, s)
                model, h = fit(model, data, device=device, seed=s, log=log, **fkw)
                hists.setdefault(name, []).append(h)
                if hasattr(model, "set_graph"):
                    model.set_graph(td.full_graph())   # chấm test trên đồ thị làm mới tại T_test
            else:
                model = sp["make"](td, s)              # baseline tĩnh: dựng từ đồ thị làm mới
            train_s = time.time() - t0
            t1 = time.time()
            r = evaluate(scorer(model, device), td.test_users, td.test_pos, seen, td.n_items, **ev)
            r["infer_s"] = time.time() - t1
            r["train_s"] = train_s
            r["params"] = count_params(model)[0] if isinstance(model, torch.nn.Module) else 0
            if sp["kind"] == "train":
                r["val_best"] = max(x.get("val_recall", float("nan")) for x in h if "val_recall" in x)
            runs.append((r, model))
            log(f"   seed {s}: " + "  ".join(f"{m} {r[m]:.4f}" for m in (f"Recall@{eval_Ks[-1]}", f"NDCG@{eval_Ks[-1]}",
                                                                          "MRR", "AUC"))
                + (f"  | val {r['val_best']:.4f}" if "val_best" in r else ""))
        keys = [m for m in runs[0][0] if m not in ("recall_curve", "n_users")]
        row = {"Mô hình": name, "Nhóm": sp.get("group", ""), "seeds": len(runs)}
        for m in keys:
            vals = np.array([r[m] for r, _ in runs], float)
            row[m] = float(vals.mean())
            if len(runs) > 1 and m in {f"Recall@{eval_Ks[-1]}", f"NDCG@{eval_Ks[-1]}", "MRR", "AUC"}:
                row[m + "_std"] = float(vals.std())
        # chọn seed theo VAL (mô hình tĩnh chỉ có 1 lần chạy)
        pick = max(runs, key=lambda x: x[0].get("val_best", x[0][f"Recall@{eval_Ks[-1]}"]))[1]
        best_models[name] = pick
        if hasattr(pick, "explain"):
            row["giải thích"] = json.dumps(pick.explain(), ensure_ascii=False)
        rows.append(row)
        curves[name] = np.mean([r["recall_curve"] for r, _ in runs], axis=0).tolist()
        try:                                           # lưu cache spec này (an toàn nếu Colab ngắt)
            if sp.get("group") == "Đề xuất" and isinstance(pick, torch.nn.Module):
                torch.save(pick.state_dict(), cp + ".pt")
            with open(cp + ".json", "w", encoding="utf-8") as f:
                json.dump({"sig": sig, "row": row, "curve": curves[name], "hist": hists.get(name)}, f, default=float)
        except Exception as e:
            log(f"   (không lưu được cache: {e})")
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(out, "results.csv"), index=False)
    with open(os.path.join(out, "curves.json"), "w", encoding="utf-8") as f:
        json.dump(curves, f)
    with open(os.path.join(out, "histories.json"), "w", encoding="utf-8") as f:
        json.dump(hists, f)
    return table, hists, best_models, curves


# Ngân sách baseline đồ thị (≈0 điểm, plateau rất sớm): ít epoch + dừng sớm chặt → tiết kiệm unit, không đổi kết luận
BASE_FIT = {"epochs": 15, "patience": 2}


def standard_specs(data, d=64, proposed_name="Đề xuất", cbf=True, content_label="− đặc trưng nội dung (ảnh + tiêu đề)",
                   ablation_seeds=(0,)):
    """Baseline chuẩn + mô hình đề xuất + ablation (mỗi ablation tắt 1 thành phần, chạy ablation_seeds)."""
    specs = [
        {"name": "Popularity", "kind": "static", "group": "Baseline", "make": lambda D, s: M.Popularity(D)},
        {"name": "RecentPopularity", "kind": "static", "group": "Baseline", "make": lambda D, s: M.RecentPopularity(D)},
        {"name": "ItemKNN", "kind": "static", "group": "Baseline", "make": lambda D, s: M.ItemKNN(D)},
    ]
    if cbf and data.item_feat is not None:
        specs.append({"name": "CBF (nội dung)", "kind": "static", "group": "Baseline", "make": lambda D, s: M.CBF(D)})
    if data.item_group is not None:
        specs.append({"name": "Kênh đã theo dõi → video mới", "kind": "static", "group": "Baseline",
                      "make": lambda D, s: M.FollowedNewest(D)})
    specs += [
        {"name": "BPR-MF", "kind": "train", "group": "Baseline", "make": lambda D, s: M.MF(D, d=d), "seeds": (0,),
         "fit_kw": BASE_FIT},
        {"name": "LightGCN", "kind": "train", "group": "Baseline", "make": lambda D, s: M.LightGCN(D, d=d), "seeds": (0,),
         "fit_kw": BASE_FIT},
        {"name": "LightGCN (huấn luyện thường)", "kind": "train", "group": "Baseline", "seeds": (0,),
         "make": lambda D, s: M.LightGCN(D, d=d), "fit_kw": {**BASE_FIT, "next_window": False, "steps_per_epoch": 20}},
        {"name": "GraphSAGE", "kind": "train", "group": "Baseline", "make": lambda D, s: M.GraphSAGE(D, d=d), "seeds": (0,),
         "fit_kw": BASE_FIT},
        {"name": proposed_name, "kind": "train", "group": "Đề xuất",
         "make": lambda D, s: M.DynHeteroGNN(D, d=d, name=proposed_name)},
    ]
    abl = [("− trọng số động (cạnh nhị phân)", dict(use_dynamic=False)),
           ("− thông tin thời gian", dict(use_time=False)),
           ("− cạnh user–user", dict(use_uu=False)),
           ("− attention theo tầng (trung bình)", dict(layer_attn=False)),
           ("− điểm ưu tiên item (độ nóng/độ mới)", dict(item_bias=False))]
    if data.item_feat is not None:
        abl.insert(2, (content_label, dict(use_content=False)))
    if data.item_group is not None:
        abl.insert(3, ("− nút kênh (đồ thị video–kênh)", dict(use_group=False)))
        abl.insert(0, ("− nhánh kênh quen × độ mới", dict(use_affinity=False)))
    elif data.n_items <= 2000:
        abl.insert(0, ("− nhánh đồng khán giả (KOL–KOL)", dict(use_cooc=False)))
    for nm, kw in abl:
        specs.append({"name": f"{proposed_name} {nm}", "kind": "train", "group": "Ablation", "seeds": ablation_seeds,
                      "make": (lambda kw, nm: lambda D, s: M.DynHeteroGNN(D, d=d, name=nm, **kw))(kw, nm)})
    if data.item_feat is not None:
        specs.append({"name": f"{proposed_name} + đầu lai nội dung (biến thể)", "kind": "train", "group": "Ablation",
                      "seeds": ablation_seeds,
                      "make": lambda D, s: M.DynHeteroGNN(D, d=d, name="+ đầu lai", content_head=True)})
    specs.append({"name": f"{proposed_name} − huấn luyện cửa sổ kế tiếp", "kind": "train", "group": "Ablation",
                  "seeds": ablation_seeds, "fit_kw": {"next_window": False},
                  "make": lambda D, s: M.DynHeteroGNN(D, d=d, name="− cửa sổ kế tiếp")})
    return specs

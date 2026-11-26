"""Web DSS âm nhạc — backend FastAPI.

Dùng lại nguyên bộ máy gợi ý của app_dss.py (cùng thư mục cha) — chỉ lấy phần tính toán, bỏ phần giao diện Gradio.
Chạy:  python server.py   →  mở http://127.0.0.1:8000
"""
import os
import sys
import time
import webbrowser
import threading

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "app_dss.py")

# ── nạp bộ máy (phần trước giao diện Gradio của app_dss.py)
t0 = time.time()
src = open(APP, encoding="utf-8").read()
engine_src = src.split("def ui_recommend(")[0]
os.environ.setdefault("MPLBACKEND", "Agg")
G = {"__name__": "dss_engine"}
exec(compile(engine_src, APP, "exec"), G)
print(f"✅ đã nạp bộ máy DSS trong {time.time() - t0:.0f}s")

from fastapi import FastAPI, Body
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

items, IIDX, PUB, ART, ART_NAME = G["items"], G["IIDX"], G["PUB"], G["ART"], G["ART_NAME"]
sec, DATA_END = G["sec"], G["DATA_END"]
CRIT, CRIT_SHORT, GROUPS, STRATS = G["CRIT"], G["CRIT_SHORT"], G["GROUPS"], G["STRATS"]
HOL_NAME, DAYPART_NAME, SEASON_NAME = G["HOL_NAME"], G["DAYPART_NAME"], G["SEASON_NAME"]


def py(o):
    """numpy / pandas → kiểu JSON."""
    if isinstance(o, dict):
        return {str(k): py(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [py(v) for v in o]
    if isinstance(o, np.ndarray):
        return [py(v) for v in o.tolist()]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else round(float(o), 4)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return o.isoformat()
    return o


def df_records(df):
    if df is None or not len(df):
        return []
    return py(df.replace([np.inf, -np.inf], np.nan).astype(object).where(df.notna(), None).to_dict("records"))


def song(i, t_sec=None):
    i = int(i)
    ref = sec(DATA_END) if t_sec is None else t_sec
    return {"id": IIDX[i], "title": items.title.iloc[i], "artist": items.artist.iloc[i], "genre": items.genre.iloc[i],
            "age_days": int(max((ref - PUB[i]) // 86400, 0))}


app = FastAPI(title="DSS âm nhạc")
app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"))


@app.get("/api/meta")
def meta():
    hol = [{"code": h, "name": HOL_NAME.get(h, h)} for h in G["CTX_VALS"]["holiday"] if h]
    return py({"strategies": STRATS, "criteria": CRIT, "criteria_short": CRIT_SHORT, "groups": GROUPS,
               "holidays": hol, "dayparts": [{"code": k, "name": v} for k, v in DAYPART_NAME.items()],
               "date_min": str(G["T_MIN"].date()), "date_max": str(G["T_MAX"].date()),
               "w_final": G["W_FINAL"], "w_expert": G["W_EXPERT"], "ctx_dims": G["CTX_DIM_NAMES"], "artists": G["ART_LIST"], "genres": G["GENRES_A"],
               "n_artists": G["NA"], "budget_default": int(np.quantile(G["COST"], .5) * 6), "budget_max": int(G["COST"].sum()),
               "presets": {k: v for k, v in G["WP"].items()}, "ltr_available": G.get("LTR") is not None,
               "song_genres": [{"name": g, "n": int((G["GEN"] == j).sum())} for j, g in enumerate(G["GEN_NAMES"])],
               "stats": {"events": int(len(G["EV_S"])), "users": int(len(G["UIDX"])), "songs": int(len(IIDX)),
                         "pairs": int(len(G["E_U"]))}})


@app.get("/api/users")
def users(date: str = "2026-10-15", hour: int = 20, seed: int = 0):
    out = []
    for label, uid in G["sample_users"](date, hour, seed=seed):
        if uid == "user_moi":
            out.append({"id": uid, "group": "mới", "label": "User mới hoàn toàn", "hist": 0, "future": 0})
            continue
        g, h, f, _ = [s.strip() for s in label.split("·")]
        out.append({"id": uid, "group": g, "label": uid, "hist": int(h.split()[0]), "future": int(f.split()[0])})
    return out


def _rec(p, strategy=None):
    return G["recommend"](p.get("user", ""), p.get("date", "2026-10-15"), int(p.get("hour", 20)),
                          p.get("daypart", "tự động"), p.get("weekend", "tự động"), p.get("holiday", "tự động"),
                          strategy or p.get("strategy", STRATS[1]), p.get("weights"), float(p.get("lam", 0)),
                          int(p.get("cap", 3)), int(p.get("k", 20)))


@app.post("/api/recommend")
def recommend(p: dict = Body(...)):
    rows, info = _rec(p)
    return _response(rows, info)


import unicodedata as _ud


def _fold(s):
    """chữ thường, bỏ dấu tiếng Việt (đ → d) để tìm không dấu."""
    s = _ud.normalize("NFD", str(s).lower().replace("đ", "d"))
    return "".join(ch for ch in s if _ud.category(ch) != "Mn")


SEARCH_TEXT = (items.title.map(_fold) + " | " + items.artist.fillna("").map(_fold)).to_numpy()
POP = np.asarray(G["N_ITEM_EV"], float)


@app.get("/api/search")
def search(q: str = "", date: str = "2026-10-31", hour: int = 20, limit: int = 24):
    """Tìm bài theo tên bài / nghệ sĩ (không phân biệt dấu). Chỉ bài đã phát hành trước thời điểm demo."""
    words = [w for w in _fold(q).split() if w]
    if not words:
        return []
    st = sec(G["parse_time"](date, hour))
    ok = np.ones(len(SEARCH_TEXT), bool)
    for w in words:
        ok &= np.char.find(SEARCH_TEXT.astype(str), w) >= 0
    ok &= PUB <= st
    idx = np.flatnonzero(ok)
    phrase = " ".join(words)                                   # khớp nguyên cụm từ được xếp trước, sau đó theo độ phổ biến
    exact = np.char.find(SEARCH_TEXT[idx].astype(str), phrase) >= 0
    idx = idx[np.lexsort((-POP[idx], ~exact))][:limit]
    out = []
    for i in idx:
        d = song(i, st); d["n_events"] = int(POP[i]); out.append(d)
    return out


@app.post("/api/demo/recommend")
def demo_recommend(p: dict = Body(...)):
    """Người dùng demo: thể loại đã chọn + lịch sử xem trong phiên → gợi ý theo thời gian thực."""
    t = G["parse_time"](p.get("date", "2026-10-31"), int(p.get("hour", 20)))
    st = sec(t)
    ids = [v for v in (p.get("history") or []) if v in IIDX]
    pos = IIDX.get_indexer(ids)
    ts = [st - (len(ids) - k) * 300 for k in range(len(ids))]          # mỗi lượt xem cách nhau 5 phút, lượt sau gần hơn
    extra = {"items": pos.tolist(), "ts": ts, "genres": p.get("genres") or []}
    strat = p.get("strategy") or (STRATS[5] if G.get("LTR") is not None else STRATS[0])
    rows, info = G["recommend"]("demo_user", p.get("date", "2026-10-31"), int(p.get("hour", 20)), p.get("daypart", "tự động"),
                                p.get("weekend", "tự động"), p.get("holiday", "tự động"), strat, None, float(p.get("lam", 0)),
                                int(p.get("cap", 3)), int(p.get("k", 20)), extra)
    out = _response(rows, info)
    out["history"] = [song(i, st) for i in pos[::-1]]
    out["strategy"] = strat
    return out


def _response(rows, info):
    st = sec(info["t"])
    recs = []
    for r in rows:
        d = song(r["i"], st)
        d.update({"reason": r["why"], "hit": bool(r["hit"]), "genre_match": bool(r.get("genre_match", False)), "ctx_lift": round(float(r["ctx"]), 2), "ctx_dims": [round(x, 2) for x in r["ctx_dims"]],
                  "crit": py(r["crit"]), "contrib": py(r["contrib"]) if r["contrib"] is not None else None})
        recs.append(d)
    a = info["a_art"]
    top_art = [{"name": ART_NAME[j], "n": int(a[j])} for j in np.argsort(-a)[:6] if a[j] > 0]
    recent = [song(i, st) for i in info["hist"][np.argsort(-info["last"])[:6]]] if len(info["hist"]) else []
    fut = [song(i, st) for i in info["fut"][:8]]
    c = info["ctx"]
    return py({"user": info["uid"], "group": GROUPS[info["grp"]], "n_hist": info["n"], "cf_src": info["cf_src"], "model": info.get("model"), "crit_short": info.get("crit_short"),
               "month_model": info["mm"], "time": info["t"].strftime("%H:00 · %d/%m/%Y"),
               "weekday": ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"][info["t"].dayofweek],
               "ctx": {"daypart": DAYPART_NAME.get(c["daypart"], c["daypart"]), "weekend": c["weekend"] == "True",
                       "season": SEASON_NAME.get(c["season"], c["season"]),
                       "holiday": HOL_NAME.get(c["holiday"], "") if c["holiday"] else ""},
               "weights": info["w"], "hits": info["hits"], "k": info["k"], "n_future": len(info["fut"]),
               "top_artists": top_art, "recent": recent, "future": fut, "items": recs})


@app.post("/api/compare")
def compare(p: dict = Body(...)):
    out = []
    for s in [STRATS[0], STRATS[1], STRATS[3], STRATS[4]] + ([STRATS[5]] if G.get("LTR") is not None else []):
        rows, info = _rec(p, s)
        ages = [max((sec(info["t"]) - PUB[r["i"]]) // 86400, 0) for r in rows]
        out.append({"strategy": s, "hits": info["hits"], "k": info["k"], "n_future": len(info["fut"]),
                    "artists": len({int(ART[r["i"]]) for r in rows}), "median_age": int(np.median(ages)) if ages else 0,
                    "top3": [items.title.iloc[r["i"]][:60] for r in rows[:3]]})
    return py(out)


@app.get("/api/editorial")
def editorial(code: str = "tet", n: int = 12, min_ev: int = 30):
    CV = G["CTX_VALS"]["holiday"]
    name = HOL_NAME.get(code, code)
    res = {"code": code, "name": name, "songs": [], "kw": None, "plan": []}
    if code in CV:
        j = CV.index(code)
        lift = np.exp(G["SLIFT_ALL"]["holiday"][:, j])
        cand = np.flatnonzero((G["N_ITEM_EV"] >= min_ev) & (lift > 1.2))
        for i in cand[np.argsort(-lift[cand])][:n]:
            d = song(i); d["lift"] = round(float(lift[i]), 2); d["n_events"] = int(G["N_ITEM_EV"][i])
            res["songs"].append(d)
        kw = G["KW_ALL"]
        if len(kw) and "mã" in kw:
            r = kw[kw["mã"] == code]
            if len(r):
                res["kw"] = py(r.iloc[0].to_dict())
    plan = G["PLAN"]
    if len(plan):
        res["plan"] = df_records(plan[plan["dịp"] == name])
    return py(res)


@app.get("/api/editorial/overview")
def editorial_overview():
    gd = G["GEN_DP"]
    return py({"kw": df_records(G["KW_ALL"]), "genre_daypart": {"genres": gd.index.tolist(),
               "dayparts": [c for c in gd.columns if c != "nên đẩy vào"],
               "values": gd.drop(columns="nên đẩy vào").to_numpy(), "best": gd["nên đẩy vào"].tolist()},
               "verify": df_records(G["VERIFY"])})


@app.get("/api/editorial/curve")
def editorial_curve(code: str = "tet", span: int = 14):
    """Đường cong dịp lễ: tỉ trọng lượt nghe của nhóm bài có từ khoá dịp (so với mọi bài) theo ngày, quanh ngày lễ, từng năm.
    Chuẩn hoá = 1 ở giai đoạn nền (15–28 ngày trước dịp)."""
    CV = G["CTX_VALS"]["holiday"]
    if code not in CV:
        return {"curves": []}
    j = CV.index(code)
    kw = G["KWM"][:, j]
    if not kw.any():
        return {"curves": [], "n_kw": 0}
    T_ = G["T"]
    dates = []
    if code in G["LUNAR"]:
        dates = list(G["LUNAR"][code])
    elif code in G["FIXED"]:
        md = G["FIXED"][code][0]
        dates = [f"{y}-{md}" for y in (2024, 2025, 2026)]
    ok = G["EV_I"] >= 0
    ev_i = G["EV_I"][ok]
    ev_day = (G["EV_S"][ok] - sec(G["DAY0"])) // 86400
    nday = int(ev_day.max()) + 1
    all_d = np.bincount(ev_day, minlength=nday).astype(float)
    curves, launches = [], []
    for ds in dates:
        d0 = int((sec(T_(ds)) - sec(G["DAY0"])) // 86400)
        if d0 - 28 < 0 or d0 + span >= nday:
            continue
        cut = sec(T_(ds)) - 60 * 86400                     # chỉ bài đã có ≥ 60 ngày trước dịp → đo "nghe lại theo mùa", không lẫn hiệu ứng ra mắt
        old = kw & (PUB <= cut)
        launches.append({"year": ds[:4], "n": int((kw & (PUB > cut) & (PUB <= sec(T_(ds)) + span * 86400)).sum())})
        if old.sum() < 3:
            continue
        kw_d = np.bincount(ev_day[old[ev_i]], minlength=nday).astype(float)
        rng = np.arange(d0 - span, d0 + span + 1)
        share = kw_d[rng] / np.maximum(all_d[rng], 1)
        base = kw_d[d0 - 28:d0 - 14].sum() / max(all_d[d0 - 28:d0 - 14].sum(), 1)
        if base <= 0:
            continue
        curves.append({"year": ds[:4], "date": ds, "values": [round(float(v / base), 3) for v in share]})
    return {"curves": curves, "days": list(range(-span, span + 1)), "n_kw": int(kw.sum()), "name": HOL_NAME.get(code, code), "launches": launches}


@app.post("/api/lineup")
def lineup(p: dict = Body(...)):
    budget, k = float(p.get("budget", 200)), int(p.get("k", 6))
    df, cov, spent, sub = G["lineup"](budget, k, p.get("must") or [], p.get("ban") or [], p.get("need") or [])
    A, COST, COLS, FANS, CO = G["A"], G["COST"], G["COLS"], G["FANS"], G["CO"]
    names = A.title.to_numpy()
    ban = set(p.get("ban") or [])

    def heur(key):
        sel, sp_ = [], 0.0
        for j in np.argsort(-key):
            if len(sel) < k and names[j] not in ban and sp_ + COST[j] <= budget:
                sel.append(int(j)); sp_ += COST[j]
        return sel, sp_

    def pack(sel, sp_, label):
        covv = len(np.unique(np.concatenate([COLS[j] for j in sel]))) if sel else 0
        tot = int(sum(FANS[j] for j in sel))
        return {"label": label, "artists": [names[j] for j in sel], "coverage": covv, "spent": round(sp_), "sum_fans": tot,
                "dup": tot - covv}
    g_sel = [int(np.flatnonzero(names == n)[0]) for n in df["nghệ sĩ"]] if len(df) else []
    comp = [pack(g_sel, spent, "Tối ưu (hệ thống)"),
            pack(*heur(A.subscribers.fillna(0).to_numpy(float)), "Chọn theo subscriber"),
            pack(*heur(FANS), "Chọn theo số fan")]
    ov = [[int(CO[a_, b_]) for b_ in g_sel] for a_ in g_sel]
    return py({"steps": df_records(df), "coverage": cov, "spent": spent, "sub_coverage": sub, "budget": p.get("budget"),
               "compare": comp, "overlap": {"names": [names[j] for j in g_sel], "matrix": ov, "fans": [int(FANS[j]) for j in g_sel]}})


_A = G["A"]
INTER = np.bincount(G["ea"][G["win"]], minlength=G["NA"]).astype(float)       # lượt tương tác 12 tháng của từng nghệ sĩ
SORTS = {"fan_moi": "fan mới mang lại", "tong_fan": "tổng fan", "tuong_tac": "lượt tương tác"}


@app.get("/api/collab")
def collab(artist: str, sort: str = "fan_moi", top: int = 12, min_fans: int = 100):
    """Nghệ sĩ A nên hợp tác với ai: xếp theo fan mới mang lại / tổng fan / lượt tương tác (12 tháng gần nhất)."""
    names = _A.title.to_numpy()
    if artist not in set(names):
        return {"rows": [], "artist": None}
    x = int(np.flatnonzero(names == artist)[0])
    COLS, FANS, CO, LIFT, TASTE = G["COLS"], G["FANS"], G["CO"], G["LIFT"], G["TASTE"]
    fx = set(COLS[x])
    new = np.array([len(set(COLS[j]) - fx) for j in range(len(names))], float)
    key = {"fan_moi": new, "tong_fan": FANS, "tuong_tac": INTER}.get(sort, new).copy()
    key[x] = -1; key[FANS < min_fans] = -1
    o = [j for j in np.argsort(-key) if key[j] >= 0][:top]
    rows = [{"artist": names[j], "genre": _A.genre.iloc[j], "fans": int(FANS[j]), "new_fans": int(new[j]), "shared": int(CO[x, j]),
             "interactions": int(INTER[j]), "subscribers": int(_A.subscribers.fillna(0).iloc[j]),
             "reach": int(len(fx) + new[j]), "taste": round(float(TASTE[x, j]), 2), "lift": round(float(np.nan_to_num(LIFT[x, j])), 2)} for j in o]
    me = {"artist": artist, "genre": _A.genre.iloc[x], "fans": int(FANS[x]), "interactions": int(INTER[x]),
          "subscribers": int(_A.subscribers.fillna(0).iloc[x])}
    return py({"rows": rows, "me": me, "sort": SORTS.get(sort, sort)})


@app.post("/api/partners")
def partners(p: dict = Body(...)):
    df = G["partners"](p.get("artist"), p.get("preset", "mở rộng"), p.get("weights") or [0.25] * 4,
                       top=int(p.get("top", 10)), min_fans=int(p.get("min_fans", 100)))
    return df_records(df)


@app.get("/api/eval")
def evaluation():
    rd = G["read_csv_safe"]
    P = G["PROC"]
    return {"three_tier": df_records(rd(os.path.join(P, "three_tier", "summary_report_months.csv"))),
            "pairs": df_records(rd(os.path.join(P, "three_tier", "chenh_lech_ghep_cap.csv"))),
            "lightgcn": df_records(rd(os.path.join(P, "lightgcn", "summary_report_months.csv"))),
            "lineup": df_records(rd(os.path.join(P, "lineup", "so_sanh_lineup.csv"))),
            "ctx_gain": df_records(rd(os.path.join(P, "three_tier", "tang_nho_ngu_canh.csv"))),
            "ltr": {"summary": df_records(rd(os.path.join(P, "three_tier_ltr", "summary_report_months.csv"))),
                    "pairs": df_records(rd(os.path.join(P, "three_tier_ltr", "chenh_lech_ghep_cap.csv"))),
                    "importance": df_records(rd(os.path.join(P, "three_tier_ltr", "muc_quan_trong_dac_trung.csv"))),
                    "gain": df_records(rd(os.path.join(P, "three_tier_ltr", "tang_nho_ngu_canh.csv")))}}


@app.exception_handler(Exception)
def on_error(request, exc):
    return JSONResponse(status_code=500, content={"error": f"{type(exc).__name__}: {exc}"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    if os.environ.get("NO_BROWSER") != "1":
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    print(f"🌐 mở http://127.0.0.1:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")

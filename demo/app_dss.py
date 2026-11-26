# ── cell 1
import os, sys, re, json, time, math, warnings
from collections import Counter, defaultdict
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore")
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220); pd.set_option("display.max_colwidth", 80)
plt.rcParams.update({"figure.figsize": (12, 4), "axes.grid": True, "grid.alpha": .3})
try:
    display
except NameError:            # chạy ngoài Jupyter
    display = print

IN_COLAB = "google.colab" in sys.modules
if IN_COLAB:
    from google.colab import drive
    drive.mount("/content/drive")
    DATA = "/content/drive/MyDrive/BIGDATA/data_music"
else:
    DATA = os.environ.get("DATA_DIR", r"G:\My Drive\BIGDATA\data_music")
PROC = os.path.join(DATA, "processed")
os.makedirs(PROC, exist_ok=True)
FAST = os.environ.get("FAST") == "1"     # chỉ dùng khi chạy thử nhanh (không đặt trên Colab)

TZ = "Asia/Ho_Chi_Minh"
T = lambda s: pd.Timestamp(s, tz=TZ)
EPOCH = pd.Timestamp(0, tz="UTC")
DATA_END = T("2026-11-01")               # dữ liệu dùng đến hết 31/10/2026


def sec(x):
    """Timestamp / Series có múi giờ → giây (int64) để so sánh nhanh bằng numpy."""
    if isinstance(x, pd.Timestamp):
        return int((x - EPOCH) // pd.Timedelta(seconds=1))
    return ((pd.Series(x) - EPOCH) // pd.Timedelta(seconds=1)).to_numpy(np.int64)


print("DATA =", DATA, "| có processed:", sorted(os.listdir(PROC))[:20])

# ── cell 2
try:
    import gradio as gr
except ImportError:
    import subprocess
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "gradio"], check=False)
    import gradio as gr
import unicodedata, html
from functools import lru_cache
import scipy.sparse as sp

GR_MAJOR = int(gr.__version__.split(".")[0])
print("Gradio", gr.__version__)

LG, TT = os.path.join(PROC, "lightgcn"), os.path.join(PROC, "three_tier")
ED, LU = os.path.join(PROC, "editorial"), os.path.join(PROC, "lineup")
CFG = json.load(open(os.path.join(LG, "config.json"), encoding="utf-8"))
HL = CFG["half_life"] or 60
EMB_MONTHS = sorted(f[:-4] for f in os.listdir(os.path.join(LG, "emb")) if f.endswith(".npz"))
print("embedding có cho các tháng:", EMB_MONTHS)

CRIT = ["Liên quan (CF)", "Nghệ sĩ quen", "Bài mới của nghệ sĩ quen", "Độ mới", "Độ hot", "Hợp ngữ cảnh"]
CRIT_SHORT = ["CF", "Quen", "Mới·quen", "Mới", "Hot", "Ngữ cảnh"]
# Riêng mô hình ngữ cảnh cá nhân (notebook 04b): đóng góp ngữ cảnh tách theo 4 tiêu chí
CTX_DIM_NAMES = ["buổi", "ngày trong tuần", "mùa", "dịp lễ"]
CRIT_LTR_SHORT = CRIT_SHORT[:5] + ["Buổi", "Ngày", "Mùa", "Dịp lễ"]
GROUPS = ["mới", "ít", "đủ"]
CTX_DIMS = ["daypart", "weekend", "season", "holiday"]
K_ART, K_ITEM, K_KW, FRESH_TAU, CTX_UNIT = 20, 10, 20, 60, 0.1
HOL_KW = {
    "tet": ["tết", "xuân", "năm mới", "chúc tết", "mùa xuân", "giao thừa", "lì xì"],
    "tet_duong": ["năm mới", "new year", "countdown", "giao thừa", "tết dương"],
    "valentine": ["valentine", "14/2", "lễ tình nhân", "tình nhân"],
    "quoc_te_phu_nu": ["8/3", "phụ nữ", "tặng mẹ", "tặng em", "người phụ nữ"],
    "30_4_1_5": ["30/4", "thống nhất", "giải phóng", "đất nước", "tổ quốc", "việt nam"],
    "vu_lan": ["vu lan", "báo hiếu", "bông hồng cài áo", "cha mẹ", "lòng mẹ", "mẹ ơi", "ơn cha", "nghĩa mẹ", "về với mẹ"],
    "quoc_khanh": ["2/9", "quốc khánh", "tổ quốc", "việt nam", "đất nước", "độc lập", "bác hồ"],
    "trung_thu": ["trung thu", "đèn ông sao", "chú cuội", "rước đèn", "trăng rằm", "chị hằng"],
    "phu_nu_vn": ["20/10", "phụ nữ", "tặng mẹ", "tặng em", "người phụ nữ"],
    "nha_giao": ["20/11", "thầy cô", "người thầy", "cô giáo", "thầy giáo", "mái trường", "bục giảng"],
    "noel": ["giáng sinh", "noel", "christmas", "merry", "jingle"],
}
HOL_NAME = {"tet": "Tết Nguyên đán", "tet_duong": "Tết dương lịch", "valentine": "Valentine 14/2",
            "quoc_te_phu_nu": "Quốc tế Phụ nữ 8/3", "30_4_1_5": "30/4 – 1/5", "vu_lan": "Vu Lan",
            "quoc_khanh": "Quốc khánh 2/9", "trung_thu": "Trung thu", "phu_nu_vn": "Phụ nữ VN 20/10",
            "nha_giao": "Nhà giáo 20/11", "noel": "Giáng sinh"}
LUNAR = {"tet": ["2025-01-29", "2026-02-17"], "trung_thu": ["2025-10-06", "2026-09-25"], "vu_lan": ["2025-09-06", "2026-08-27"]}
FIXED = {"tet_duong": ["01-01", "12-31"], "valentine": ["02-14"], "quoc_te_phu_nu": ["03-08"], "30_4_1_5": ["04-30", "05-01"],
         "quoc_khanh": ["09-02"], "phu_nu_vn": ["10-20"], "nha_giao": ["11-20"], "noel": ["12-24", "12-25"]}
DAYPART_NAME = {"sang": "sáng", "trua": "trưa", "chieu": "chiều", "toi": "tối", "khuya": "khuya"}
SEASON_NAME = {"xuan": "xuân", "ha": "hạ", "thu": "thu", "dong": "đông"}


def ctx_of(t):
    """Ngữ cảnh của thời điểm t — đúng quy tắc của notebook 01."""
    h = t.hour
    dp = "khuya" if h <= 4 or h >= 22 else "sang" if h <= 10 else "trua" if h <= 13 else "chieu" if h <= 17 else "toi"
    season = {2: "xuan", 3: "xuan", 4: "xuan", 5: "ha", 6: "ha", 7: "ha", 8: "thu", 9: "thu", 10: "thu"}.get(t.month, "dong")
    d = t.tz_localize(None).normalize()
    hol = ""
    for name, dates in LUNAR.items():
        span = 7 if name == "tet" else 1
        if any(abs((d - pd.Timestamp(x)).days) <= span for x in dates):
            hol = name
    if not hol:
        md = t.strftime("%m-%d")
        hol = next((n for n, ds in FIXED.items() if md in ds), "")
    return {"daypart": dp, "weekend": str(t.dayofweek >= 5), "season": season, "holiday": hol}

# ── cell 4
t0 = time.time()
events = pd.read_parquet(os.path.join(PROC, "events_clean.parquet"), columns=["user_id", "video_id", "ts"] + CTX_DIMS)
items = pd.read_parquet(os.path.join(PROC, "items.parquet"),
                        columns=["video_id", "channel_id", "artist", "title", "genre", "published_at"]).set_index("video_id").sort_index()
items["title"] = items.title.fillna("").astype(str)
IIDX = items.index
NI = len(IIDX)
ART_CODE = {a: i for i, a in enumerate(sorted(items.channel_id.unique()))}
NA_ALL = len(ART_CODE)
ART = items.channel_id.map(ART_CODE).to_numpy(np.int64)
ART_NAME = items.groupby("channel_id").artist.first().reindex(sorted(ART_CODE)).fillna("").to_numpy()
GEN_NAMES = sorted(items.genre.fillna("Khác").unique())
GEN = items.genre.fillna("Khác").map({g: i for i, g in enumerate(GEN_NAMES)}).to_numpy(np.int64)
PUB = sec(items.published_at)
EV_I = IIDX.get_indexer(events.video_id).astype(np.int64)
EV_S = sec(events.ts)
CTX_VALS, EV_C = {}, {}
for d in CTX_DIMS:
    s = events[d].astype(str)
    CTX_VALS[d] = sorted(s.unique())
    EV_C[d] = s.map({v: i for i, v in enumerate(CTX_VALS[d])}).to_numpy(np.int16)
norm_title = items.title.map(lambda s: unicodedata.normalize("NFC", s).lower())
KWM = np.zeros((NI, len(CTX_VALS["holiday"])), bool)
for j, h in enumerate(CTX_VALS["holiday"]):
    if h in HOL_KW:
        pat = re.compile("|".join(r"(?<!\w)" + re.escape(unicodedata.normalize("NFC", k)) + r"(?!\w)" for k in HOL_KW[h]))
        KWM[:, j] = norm_title.str.contains(pat).to_numpy()

# ── cạnh (user, bài): lần đầu, lần cuối, số lượt — sắp theo user để lấy lịch sử nhanh
ok = EV_I >= 0
uc, UIDX = pd.factorize(events.user_id.to_numpy()[ok])
key = uc.astype(np.int64) * NI + EV_I[ok]
order = np.argsort(key, kind="stable")
ks, ss = key[order], EV_S[ok][order]
brk = np.r_[0, np.flatnonzero(np.diff(ks)) + 1]
E_U = (ks[brk] // NI).astype(np.int64); E_I = (ks[brk] % NI).astype(np.int64)
E_FIRST = np.minimum.reduceat(ss, brk); E_LAST = np.maximum.reduceat(ss, brk); E_N = np.diff(np.r_[brk, len(ks)])
U_START = np.searchsorted(E_U, np.arange(len(UIDX) + 1))
UIDX = pd.Index(UIDX)
evo = np.argsort(uc, kind="stable")             # sự kiện xếp theo user (cho đặc trưng ngữ cảnh cá nhân)
UE_I, UE_S = EV_I[ok][evo], EV_S[ok][evo]
UE_DP, UE_WE = EV_C["daypart"][ok][evo].astype(np.int64), EV_C["weekend"][ok][evo].astype(np.int64)
UE_START = np.searchsorted(uc[evo], np.arange(len(UIDX) + 1))
del key, order, ks, ss, brk, uc, evo

# ── lượt theo ngày cho độ hot (ngày tính theo giờ Việt Nam)
DAY0 = T(str(events.ts.min().tz_convert(TZ).date()))
NDAY = int((DATA_END - DAY0) / pd.Timedelta(days=1)) + 1
dd = (EV_S[ok] - sec(DAY0)) // 86400
DAILY = np.bincount(dd * NI + EV_I[ok], minlength=NDAY * NI).reshape(NDAY, NI).astype(np.float32)
CUM = np.vstack([np.zeros((1, NI), np.float32), np.cumsum(DAILY, 0)]); del DAILY, dd
N_ITEM_EV = np.bincount(EV_I[ok], minlength=NI)
print(f"{len(events):,} sự kiện | {len(UIDX):,} user | {len(E_U):,} cặp (user, bài) | {NI:,} bài | {time.time() - t0:.0f}s")

W = json.load(open(os.path.join(TT, "trong_so.json"), encoding="utf-8")) if os.path.exists(os.path.join(TT, "trong_so.json")) else {}
W_EXPERT = np.array(W.get("W_EXPERT", [[0, 0, 0, .25, .5, .25], [.145, .239, .374, .081, .081, .081], [.239, .145, .374, .081, .081, .081]]))
W_FINAL = np.array(W.get("W_FINAL", W_EXPERT))
print("trọng số:", "three_tier/trong_so.json" if W else "mặc định (chưa có kết quả notebook 04)")

# ── cell 5
def context_lift(before):
    """Như notebook 04: log-lift ngữ cảnh mức bài, làm trơn chung → nghệ sĩ → bài (+ từ khoá dịp lễ)."""
    before = before & (EV_I >= 0)
    hi = EV_I[before]
    slift, kw_rows = {}, []
    for d in CTX_DIMS:
        nv = len(CTX_VALS[d])
        cnt = np.bincount(hi * nv + EV_C[d][before], minlength=NI * nv).reshape(NI, nv).astype(np.float64)
        pv = (cnt.sum(0) + 1) / (cnt.sum() + nv)
        acnt = np.zeros((NA_ALL, nv)); np.add.at(acnt, ART, cnt)
        prior = ((acnt + K_ART) / (acnt.sum(1, keepdims=True) * pv + K_ART))[ART]
        if d == "holiday":
            for j, h in enumerate(CTX_VALS[d]):
                m_ = KWM[:, j]
                if not h or not m_.any():
                    continue
                o, e = cnt[m_, j].sum(), cnt[m_].sum() * pv[j]
                kl = max((o + K_KW) / (e + K_KW), 1.0)
                prior[m_, j] *= kl
                kw_rows.append({"dịp": HOL_NAME.get(h, h), "mã": h, "bài có từ khoá": int(m_.sum()),
                                "lượt trong dịp": int(o), "kỳ vọng": round(float(e), 1), "mức tăng (×)": round(float(kl), 2)})
        lift_i = (cnt + K_ITEM * prior) / (cnt.sum(1, keepdims=True) * pv + K_ITEM)
        slift[d] = np.clip(np.log(lift_i), -3, 3).astype(np.float32)
    return slift, pd.DataFrame(kw_rows)


@lru_cache(maxsize=4)
def ctx_month(mm):
    return context_lift(EV_S < sec(T(mm + "-01")))


@lru_cache(maxsize=3)
def emb_month(mm):
    z = np.load(os.path.join(LG, "emb", f"{mm}.npz"), allow_pickle=True)
    E = np.zeros((NI, z["item_emb"].shape[1]), np.float32)
    pos = IIDX.get_indexer(z["item_ids"]); okp = pos >= 0
    E[pos[okp]] = z["item_emb"][okp].astype(np.float32)
    has = np.zeros(NI, bool); has[pos[okp]] = True
    return E, has, pd.Index(z["user_ids"]), z["user_emb"]


def hot_at(t):
    d = int((sec(t) - sec(DAY0)) // 86400)
    d = min(max(d, 0), NDAY)
    h = np.log1p(CUM[d] - CUM[max(d - 30, 0)])
    return h / max(h.max(), 1e-9)


def ctx_score(slift, ctx):
    s = np.zeros(NI, np.float32)
    for d in CTX_DIMS:
        v = str(ctx.get(d, ""))
        if v in CTX_VALS[d]:
            s += slift[d][:, CTX_VALS[d].index(v)]
    return s


def cap_top(order, k, cap):
    out, cnt = [], Counter()
    for i in order:
        if cnt[ART[i]] < cap:
            out.append(i); cnt[ART[i]] += 1
            if len(out) == k:
                break
    return out


def user_hist(uid, st):
    """Cạnh của user có lần đầu < st (lịch sử) và các bài lần đầu trong [st, st + 7 ngày) (để kiểm chứng)."""
    if uid not in UIDX:
        return np.array([], np.int64), np.array([], np.int64), np.array([], np.int64)
    c = UIDX.get_loc(uid)
    sl = slice(U_START[c], U_START[c + 1])
    ei, ef, el = E_I[sl], E_FIRST[sl], E_LAST[sl]
    h = ef < st
    fut = ei[(ef >= st) & (ef < st + 7 * 86400) & (PUB[ei] <= st)]     # chỉ bài đã phát hành lúc gợi ý (gợi ý được)
    return ei[h], np.minimum(el[h], st), fut

# ── cell 7
# ════════ Đặc trưng cho mô hình xếp hạng ngữ cảnh cá nhân (dùng chung notebook 04b ↔ web) ════════
BETA_P = 5.0          # làm trơn ngữ cảnh cá nhân về mức chung của chính user (dữ liệu từng buổi rất thưa)
NEWPREF_A = 3.0       # làm trơn "sở thích bài mới" của user về mức chung
FEATS_BASE = ["cf", "quen", "moi_quen", "do_moi", "hot", "log_tuoi_bai", "log_pho_bien", "da_nghe_nghe_si",
              "ti_le_nghe_si", "nghe_si_gan_day", "gu_the_loai", "log_so_bai_user", "so_thich_bai_moi",
              "so_thich_bai_moi_x_do_moi", "nhanh", "co_cf", "the_loai"]
FEATS_GCTX = ["ngu_canh_buoi", "ngu_canh_cuoi_tuan", "ngu_canh_mua", "ngu_canh_dip_le", "tu_khoa_dip_le",
              "q_buoi", "q_cuoi_tuan", "q_mua", "q_dip_le_ma"]
# Biến PHÂN LOẠI (LightGBM tách theo nhóm giá trị, không coi là số có thứ tự): ngữ cảnh thô của truy vấn, thể loại bài, nhánh user
CAT_FEATS = ["the_loai", "nhanh", "q_buoi", "q_cuoi_tuan", "q_mua", "q_dip_le_ma"]
FEATS_PCTX = ["ca_nhan_the_loai_x_buoi", "ca_nhan_the_loai_x_cuoi_tuan", "ca_nhan_nghe_si_x_buoi",
              "ca_nhan_nghe_si_x_cuoi_tuan", "user_hoat_dong_buoi_nay"]
# Đặc trưng ngữ cảnh chia theo TỪNG TIÊU CHÍ (chung + cá nhân của tiêu chí đó). Mùa và dịp lễ chỉ có phần chung:
# phân tích dữ liệu cho thấy dịp lễ không mang tính cá nhân (tương quan 0,11), mùa chỉ có ~2 lần lặp/user.
FEATS_DIM = {"buổi": ["ngu_canh_buoi", "q_buoi", "ca_nhan_the_loai_x_buoi", "ca_nhan_nghe_si_x_buoi", "user_hoat_dong_buoi_nay"],
             "ngày trong tuần": ["ngu_canh_cuoi_tuan", "q_cuoi_tuan", "ca_nhan_the_loai_x_cuoi_tuan", "ca_nhan_nghe_si_x_cuoi_tuan"],
             "mùa": ["ngu_canh_mua", "q_mua"],
             "dịp lễ": ["ngu_canh_dip_le", "tu_khoa_dip_le", "q_dip_le_ma"]}
FEATSETS = {"không ngữ cảnh": FEATS_BASE,
            **{f"chỉ {d}": FEATS_BASE + f for d, f in FEATS_DIM.items()},
            "ngữ cảnh chung": FEATS_BASE + FEATS_GCTX,
            "ngữ cảnh cá nhân": FEATS_BASE + FEATS_GCTX + FEATS_PCTX}
FEAT_TEXT = {  # câu giải thích khi đặc trưng đóng góp nhiều nhất
    "cf": "giống gu các bài bạn đã nghe", "quen": "vì bạn hay nghe nghệ sĩ này", "moi_quen": "bài mới của nghệ sĩ bạn theo dõi",
    "do_moi": "bài mới phát hành", "hot": "đang hot 30 ngày qua", "log_tuoi_bai": "độ mới của bài", "log_pho_bien": "bài được nhiều người nghe",
    "da_nghe_nghe_si": "nghệ sĩ bạn đã nghe", "ti_le_nghe_si": "nghệ sĩ chiếm nhiều trong lịch sử của bạn",
    "nghe_si_gan_day": "bạn vừa nghe nghệ sĩ này gần đây", "gu_the_loai": "đúng thể loại bạn thích", "the_loai": "thể loại phù hợp",
    "q_buoi": "hợp buổi này", "q_cuoi_tuan": "hợp ngày này trong tuần", "q_mua": "hợp mùa này", "q_dip_le_ma": "hợp dịp lễ",
    "so_thich_bai_moi": "bạn thường nghe bài mới", "so_thich_bai_moi_x_do_moi": "bạn thường nghe bài mới ra",
    "ngu_canh_buoi": "hợp buổi này", "ngu_canh_cuoi_tuan": "hợp ngày này trong tuần", "ngu_canh_mua": "hợp mùa này",
    "ngu_canh_dip_le": "hợp dịp lễ", "tu_khoa_dip_le": "bài đúng chủ đề dịp lễ",
    "ca_nhan_the_loai_x_buoi": "bạn hay nghe thể loại này vào buổi này", "ca_nhan_the_loai_x_cuoi_tuan": "bạn hay nghe thể loại này vào ngày này",
    "ca_nhan_nghe_si_x_buoi": "bạn hay nghe nghệ sĩ này vào buổi này", "ca_nhan_nghe_si_x_cuoi_tuan": "bạn hay nghe nghệ sĩ này vào ngày này",
}


def assemble(r):
    """r: dict các mảng 1-D cùng độ dài (mỗi phần tử = 1 cặp truy vấn × bài ứng viên) → DataFrame đặc trưng đầy đủ.
    Số đếm (n_*) lấy từ lịch sử của user TRƯỚC mốc thời gian; P_* là tỉ lệ chung."""
    f = {}
    n_u = r["n_u"].astype(np.float32)
    f["cf"], f["quen"], f["moi_quen"], f["do_moi"], f["hot"] = r["cf"], r["quen"], r["moi_quen"], r["do_moi"], r["hot"]
    f["log_tuoi_bai"] = np.log1p(np.maximum(r["tuoi_bai"], 0))
    f["log_pho_bien"] = np.log1p(r["pho_bien"])
    f["da_nghe_nghe_si"] = (r["n_ua"] > 0).astype(np.float32)
    f["ti_le_nghe_si"] = r["n_ua"] / np.maximum(n_u, 1)
    f["nghe_si_gan_day"] = r["nghe_si_gan_day"]
    pug = (r["n_ug"] + 1.0 * r["P_g"]) / (n_u + 1.0)                       # P_u(thể loại), làm trơn về chung
    f["gu_the_loai"] = np.log(pug / r["P_g"])
    f["log_so_bai_user"] = np.log1p(n_u)
    f["so_thich_bai_moi"] = r["so_thich_bai_moi"]
    f["so_thich_bai_moi_x_do_moi"] = r["so_thich_bai_moi"] * r["do_moi"]
    f["nhanh"], f["co_cf"], f["the_loai"] = r["nhanh"], r["co_cf"], r["the_loai"]
    # ngữ cảnh chung (mức bài, như notebook 04)
    f["ngu_canh_buoi"], f["ngu_canh_cuoi_tuan"], f["ngu_canh_mua"], f["ngu_canh_dip_le"] = r["g_buoi"], r["g_cuoi_tuan"], r["g_mua"], r["g_dip_le"]
    f["tu_khoa_dip_le"], f["q_buoi"], f["q_cuoi_tuan"] = r["tu_khoa"], r["q_buoi"], r["q_cuoi_tuan"]
    f["q_mua"], f["q_dip_le_ma"] = r["q_mua"], r["q_dip_le_ma"]          # mã dịp lễ: 0 = không phải dịp lễ
    # ngữ cảnh CÁ NHÂN: user này nghe thể loại / nghệ sĩ của bài ở buổi (ngày) hiện tại nhiều hơn mức thường của CHÍNH user bao nhiêu
    f["ca_nhan_the_loai_x_buoi"] = np.log(((r["n_ugc"] + BETA_P * pug) / (r["n_uc"] + BETA_P)) / pug)
    f["ca_nhan_the_loai_x_cuoi_tuan"] = np.log(((r["n_ugw"] + BETA_P * pug) / (r["n_uw"] + BETA_P)) / pug)
    s_ua = (r["n_ua"] + 0.5) / (n_u + 0.5 * 30)
    fam = r["n_ua"] > 0
    f["ca_nhan_nghe_si_x_buoi"] = np.where(fam, np.log(((r["n_uac"] + BETA_P * s_ua) / (r["n_uc"] + BETA_P)) / s_ua), 0.0)
    f["ca_nhan_nghe_si_x_cuoi_tuan"] = np.where(fam, np.log(((r["n_uaw"] + BETA_P * s_ua) / (r["n_uw"] + BETA_P)) / s_ua), 0.0)
    f["user_hoat_dong_buoi_nay"] = np.log(((r["n_uc"] + 1.0 * r["P_c"]) / (n_u + 1.0)) / r["P_c"])
    return pd.DataFrame({k: np.asarray(v, np.float32) for k, v in f.items()})[FEATS_BASE + FEATS_GCTX + FEATS_PCTX]

# ── cell 8
GEN_NAMES = sorted(items.genre.fillna("Khác").unique())
GEN = items.genre.fillna("Khác").map({g: i for i, g in enumerate(GEN_NAMES)}).to_numpy(np.int64)
NG, ND, NW = len(GEN_NAMES), len(CTX_VALS["daypart"]), len(CTX_VALS["weekend"])
LTR, LTR_FEATS = None, []
LTR_PATH = os.path.join(PROC, "three_tier_ltr", "ltr_ngu_canh_ca_nhan.txt")
try:
    import lightgbm as lgb
    if os.path.exists(LTR_PATH):
        LTR = lgb.Booster(model_file=LTR_PATH); LTR_FEATS = LTR.feature_name()
except ImportError:
    print("⚠️ chưa cài lightgbm (pip install lightgbm)")
print("mô hình ngữ cảnh cá nhân:", f"có ({LTR.num_trees()} cây, {len(LTR_FEATS)} đặc trưng)" if LTR else "chưa có — chạy notebook 04b")
PAIR_NEW = ((E_FIRST - PUB[E_I]) / 86400 <= 7)
FEAT_CRIT = {"cf": 0, "gu_the_loai": 0, "the_loai": 0, "quen": 1, "da_nghe_nghe_si": 1, "ti_le_nghe_si": 1, "nghe_si_gan_day": 1, "moi_quen": 2,
             "do_moi": 3, "log_tuoi_bai": 3, "so_thich_bai_moi": 3, "so_thich_bai_moi_x_do_moi": 3, "hot": 4, "log_pho_bien": 4}
FEAT_CRIT.update({"ngu_canh_buoi": 5, "ca_nhan_the_loai_x_buoi": 5, "ca_nhan_nghe_si_x_buoi": 5, "user_hoat_dong_buoi_nay": 5, "q_buoi": 5,
                  "ngu_canh_cuoi_tuan": 6, "ca_nhan_the_loai_x_cuoi_tuan": 6, "ca_nhan_nghe_si_x_cuoi_tuan": 6, "q_cuoi_tuan": 6,
                  "ngu_canh_mua": 7, "q_mua": 7, "ngu_canh_dip_le": 8, "tu_khoa_dip_le": 8, "q_dip_le_ma": 8})


@lru_cache(maxsize=4)
def month_globals(mm):
    m = sec(T(mm + "-01"))
    b = (EV_S < m) & (EV_I >= 0)
    P_g = ((np.bincount(GEN[EV_I[b]], minlength=NG) + 1) / (b.sum() + NG)).astype(np.float32)
    P_c = ((np.bincount(EV_C["daypart"][b], minlength=ND) + 1) / (b.sum() + ND)).astype(np.float32)
    fb = E_FIRST < m
    return P_g, P_c, float(PAIR_NEW[fb].mean()), np.bincount(E_I[fb], minlength=NI).astype(np.float32)


GENRE_BOOST = 2.5     # cộng thêm (× độ lệch chuẩn điểm top-200) cho bài thuộc thể loại người dùng demo đã chọn
GENRE_PRIOR = 2.0     # người dùng demo chọn thể loại → coi như đã nghe 2 lượt mỗi thể loại (chỉ ảnh hưởng đặc trưng thể loại)


def ltr_rank(uid, st, mm, ctx, C, grp, seen, has_cf, slift, extra=None):
    """Ứng viên (top-60 của 3 cách chấm) → đặc trưng → điểm mô hình + đóng góp từng đặc trưng (SHAP).
    extra: lịch sử phiên của người dùng demo {items, ts, genres} — ghép vào lịch sử để gợi ý theo thời gian thực."""
    P_g, P_c, gl, pop = month_globals(mm)
    bad = seen | (PUB > st)
    wf, we_ = W_FINAL[grp].copy(), W_EXPERT[grp].copy()
    if grp == 0:
        wf[:3] = 0; we_[:3] = 0
    tops = [np.argsort(-np.where(bad, -np.inf, s))[:60] for s in
            (wf / wf.sum() @ C, we_ / we_.sum() @ C, 10 * (C[1] > 0) + C[3] + 1e-3 * C[4])]
    gsel = [GEN_NAMES.index(g) for g in (extra or {}).get("genres", []) if g in GEN_NAMES]
    gsel = sorted(set(gsel) | set(GEN[np.asarray((extra or {}).get("items", []), np.int64)].tolist()))   # + thể loại đã xem trong phiên
    if gsel:                                     # thêm ứng viên: bài mới + hot thuộc thể loại đã chọn / đã xem
        for g_ in gsel:                          # mỗi thể loại 30 bài để thể loại nhỏ không bị lấn
            tops.append(np.argsort(-np.where(bad | (GEN != g_), -np.inf, C[3] + C[4] + C[0]))[:30])
    it = np.unique(np.concatenate(tops)); it = it[~bad[it]]
    if uid in UIDX:
        c = UIDX.get_loc(uid); sl = slice(UE_START[c], UE_START[c + 1]); h = UE_S[sl] < st
        ii, dp, we, ts = UE_I[sl][h], UE_DP[sl][h], UE_WE[sl][h], UE_S[sl][h]
        esl = slice(U_START[c], U_START[c + 1]); fh = E_FIRST[esl] < st
        k_new, n_pair = PAIR_NEW[esl][fh].sum(), fh.sum()
    else:
        ii = dp = we = ts = np.array([], np.int64); k_new = n_pair = 0
    if extra and len(extra.get("items", [])):     # bài vừa xem trong phiên (ngữ cảnh = lúc xem)
        xi, xt = np.asarray(extra["items"], np.int64), np.asarray(extra["ts"], np.int64)
        xc = [ctx_of(pd.Timestamp(int(s), unit="s", tz="UTC").tz_convert(TZ)) for s in xt]
        xdp = np.array([CTX_VALS["daypart"].index(x["daypart"]) if x["daypart"] in CTX_VALS["daypart"] else 0 for x in xc], np.int64)
        xwe = np.array([CTX_VALS["weekend"].index(x["weekend"]) if x["weekend"] in CTX_VALS["weekend"] else 0 for x in xc], np.int64)
        ii, dp, we, ts = np.r_[ii, xi], np.r_[dp, xdp], np.r_[we, xwe], np.r_[ts, xt]
        k_new += int(((xt - PUB[xi]) / 86400 <= 7).sum()); n_pair += len(xi)
    g, ar = GEN[ii], ART[ii]
    n_ug = np.bincount(g, minlength=NG).astype(float)
    n_prior = 0.0
    for gi_ in gsel:
        n_ug[gi_] += GENRE_PRIOR; n_prior += GENRE_PRIOR
    n_ugc = np.bincount(g * ND + dp, minlength=NG * ND).reshape(NG, ND)
    n_ugw = np.bincount(g * NW + we, minlength=NG * NW).reshape(NG, NW)
    n_uc, n_uw = np.bincount(dp, minlength=ND), np.bincount(we, minlength=NW)
    n_ua = np.bincount(ar, minlength=NA_ALL); n_uac = np.bincount(ar * ND + dp, minlength=NA_ALL * ND).reshape(NA_ALL, ND)
    n_uaw = np.bincount(ar * NW + we, minlength=NA_ALL * NW).reshape(NA_ALL, NW)
    last = np.full(NA_ALL, -np.inf); np.maximum.at(last, ar, ts.astype(float))
    rec = np.where(np.isfinite(last), np.exp(-(st - last) / 86400 / 30), 0.0)
    new_pref = (k_new + NEWPREF_A * gl) / (n_pair + NEWPREF_A)
    cv = lambda d: CTX_VALS[d].index(str(ctx[d])) if str(ctx[d]) in CTX_VALS[d] else 0
    dq, wq, sq, hq = cv("daypart"), cv("weekend"), cv("season"), cv("holiday")
    is_h = float(str(ctx["holiday"]) != "")
    L = len(it); gi, ai = GEN[it], ART[it]; full = lambda v: np.full(L, v, np.float32)
    r = {"cf": C[0][it], "quen": C[1][it], "moi_quen": C[2][it], "do_moi": C[3][it], "hot": C[4][it],
         "tuoi_bai": (st - PUB[it]) / 86400, "pho_bien": pop[it], "n_u": full(len(ii) + n_prior), "n_ua": n_ua[ai].astype(np.float32),
         "nghe_si_gan_day": rec[ai], "n_ug": n_ug[gi].astype(np.float32), "P_g": P_g[gi], "P_c": full(P_c[dq]),
         "so_thich_bai_moi": full(new_pref), "nhanh": full(grp), "co_cf": has_cf[it].astype(np.float32),
         "g_buoi": slift["daypart"][it, dq], "g_cuoi_tuan": slift["weekend"][it, wq], "g_mua": slift["season"][it, sq],
         "g_dip_le": slift["holiday"][it, hq], "tu_khoa": (KWM[it, hq] & bool(is_h)).astype(np.float32),
         "q_buoi": full(dq), "q_cuoi_tuan": full(wq), "q_mua": full(sq), "q_dip_le_ma": full(hq), "the_loai": gi.astype(np.float32),
         "n_ugc": n_ugc[gi, dq].astype(np.float32), "n_uc": full(n_uc[dq]), "n_ugw": n_ugw[gi, wq].astype(np.float32), "n_uw": full(n_uw[wq]),
         "n_uac": n_uac[ai, dq].astype(np.float32), "n_uaw": n_uaw[ai, wq].astype(np.float32)}
    X = assemble(r)[LTR_FEATS]
    return it, LTR.predict(X), LTR.predict(X, pred_contrib=True)[:, :-1]


def ltr_explain(contrib, i, ctx):
    """SHAP của 1 bài → (câu lý do cá nhân hoá, đóng góp dương gộp theo 6 tiêu chí để vẽ thanh màu)."""
    j = max((k for k, f2 in enumerate(LTR_FEATS) if f2 in FEAT_CRIT), key=lambda k: contrib[k]); f = LTR_FEATS[j]   # chỉ đặc trưng giải thích được
    dpn = DAYPART_NAME.get(ctx["daypart"], ctx["daypart"]); wen = "cuối tuần" if ctx["weekend"] == "True" else "ngày thường"
    txt = {"ca_nhan_the_loai_x_buoi": f"bạn hay nghe {items.genre.iloc[i]} vào buổi {dpn}",
           "ca_nhan_the_loai_x_cuoi_tuan": f"bạn hay nghe {items.genre.iloc[i]} vào {wen}",
           "ca_nhan_nghe_si_x_buoi": f"bạn hay nghe {items.artist.iloc[i]} vào buổi {dpn}",
           "ca_nhan_nghe_si_x_cuoi_tuan": f"bạn hay nghe {items.artist.iloc[i]} vào {wen}",
           "ngu_canh_buoi": f"bài hợp buổi {dpn}", "ngu_canh_dip_le": f"bài hợp dịp {HOL_NAME.get(ctx['holiday'], 'lễ')}",
           "tu_khoa_dip_le": f"đúng chủ đề {HOL_NAME.get(ctx['holiday'], 'dịp lễ')}"}.get(f, FEAT_TEXT.get(f, f))
    cv = np.zeros(len(CRIT_LTR_SHORT))
    for k, f2 in enumerate(LTR_FEATS):
        if f2 in FEAT_CRIT and contrib[k] > 0:
            cv[FEAT_CRIT[f2]] += contrib[k]
    return txt, cv

# ── cell 10
STRATS = ["3 tầng · hiệu chỉnh từ dữ liệu", "3 tầng · AHP chuyên gia", "3 tầng · tuỳ chỉnh trọng số",
          "Baseline: nghệ sĩ quen → bài mới", "Baseline: hot 30 ngày", "3 tầng · ngữ cảnh cá nhân (mô hình học)"]
LTR_STRAT = STRATS[5]
REASON = ["giống gu các bài bạn đã nghe", "vì bạn hay nghe nghệ sĩ này", "bài mới của nghệ sĩ bạn theo dõi",
          "bài mới phát hành", "đang hot 30 ngày qua", "hợp thời điểm hiện tại"]
T_MIN, T_MAX = T(EMB_MONTHS[0] + "-01"), DATA_END - pd.Timedelta(hours=1)


def parse_time(date_str, hour):
    try:
        t = T(f"{str(date_str).strip()[:10]} {int(hour):02d}:00")
    except Exception:
        t = T("2026-10-15 20:00")
    return min(max(t, T_MIN), T_MAX)


def recommend(uid, date_str, hour, dp_o="tự động", we_o="tự động", hol_o="tự động", strategy=STRATS[0],
              custom=None, lam=0.0, cap=3, k=20, extra=None):
    """extra (người dùng demo): {"items": [chỉ số bài đã xem trong phiên], "ts": [giây], "genres": [thể loại đã chọn]}."""
    t = parse_time(date_str, hour)
    st = sec(t)
    mm = t.strftime("%Y-%m")
    mm = max([m for m in EMB_MONTHS if m <= mm] or EMB_MONTHS[:1])
    ctx = ctx_of(t)
    if dp_o != "tự động":
        ctx["daypart"] = dp_o
    if we_o != "tự động":
        ctx["weekend"] = str(we_o == "cuối tuần")
    if hol_o != "tự động":
        ctx["holiday"] = "" if hol_o == "(không)" else hol_o
    uid = (uid or "").strip()
    hist, last, fut = user_hist(uid, st)
    if extra and len(extra.get("items", [])):     # ghép lịch sử phiên → gu (fold-in), nghệ sĩ quen, nhánh, bài đã xem cập nhật ngay
        hist = np.r_[hist, np.asarray(extra["items"], np.int64)]; last = np.r_[last, np.asarray(extra["ts"], np.int64)]
    n = len(hist)
    grp = 0 if n == 0 else (1 if n <= 4 else 2)

    E, has_cf, eu, ue = emb_month(mm)
    cf_src = "không có (user mới)"
    v = None
    if uid in eu:
        v = ue[eu.get_loc(uid)].astype(np.float32); cf_src = f"embedding LightGCN (tháng {mm})"
    elif n:
        m_ = has_cf[hist]
        if m_.any():
            w = np.maximum(0.5 ** ((st - last[m_]) / 86400 / HL), 0.05)
            v = (w[:, None] * E[hist[m_]]).sum(0) / w.sum(); cf_src = f"fold-in từ {m_.sum()} bài đã nghe"
    cf = np.zeros(NI, np.float32)
    if v is not None:
        x = E @ v
        lo, hi = x[has_cf].min(), x[has_cf].max()
        cf = np.where(has_cf, (x - lo) / max(hi - lo, 1e-9), 0).astype(np.float32)
    a_art = np.bincount(ART[hist], minlength=NA_ALL).astype(np.float32)
    a = a_art[ART]
    an = np.log1p(a) / max(np.log1p(a.max()), 1e-9)
    fr = np.exp(-np.maximum(st - PUB, 0) / 86400 / FRESH_TAU)
    hot = hot_at(t)
    slift, _ = ctx_month(mm)
    craw = ctx_score(slift, ctx)
    cx = 1 / (1 + np.exp(-craw))
    cdim = [ctx_score(slift, {d: ctx[d]}) for d in CTX_DIMS]     # từng chiều (chỉ để hiển thị cho mô hình 04b)
    C = np.vstack([cf, an, (a > 0) * fr, fr, hot, cx])

    seen = np.zeros(NI, bool); seen[hist] = True
    ltr = None
    if strategy == LTR_STRAT:
        if LTR is None:
            raise ValueError("Chưa có mô hình ngữ cảnh cá nhân — chạy notebook 04b rồi giải nén three_tier_ltr.zip vào processed/")
        it, pr, ctb = ltr_rank(uid, st, mm, ctx, C, grp, seen, has_cf, slift, extra)
        sc = np.full(NI, -np.inf); sc[it] = pr; w = None
        ltr = {int(i): c for i, c in zip(it, ctb)}
    elif strategy.startswith("Baseline: nghệ sĩ"):
        sc = 10 * (a > 0) + fr + 1e-3 * hot; w = None
    elif strategy.startswith("Baseline: hot"):
        sc = hot + 1e-3 * fr; w = None
    else:
        w = np.array(custom if strategy.endswith("tuỳ chỉnh trọng số") and custom is not None
                     else (W_EXPERT if "chuyên gia" in strategy else W_FINAL)[grp], float)
        if grp == 0:
            w[:3] = 0
        w[5] += float(lam) * CTX_UNIT
        w = w / max(w.sum(), 1e-9)
        sc = w @ C
    sc = np.where(seen | (PUB > st), -np.inf, sc)
    gmatch = np.zeros(NI, bool)
    if extra is not None:
        # Người dùng demo — sở thích thể loại = khai báo ban đầu (giảm dần) + thể loại thực tế đã xem trong phiên (tăng dần)
        xi = np.asarray(extra.get("items", []), np.int64); nx = len(xi)
        gw = np.zeros(NG)
        for g in extra.get("genres", []):
            if g in GEN_NAMES:
                gw[GEN_NAMES.index(g)] += 1.0 / (1 + nx / 3)
        if nx:
            gw += np.bincount(GEN[xi], minlength=NG) / nx * (nx / (nx + 2))
        gmatch = gw[GEN] >= 0.25
        fin = np.isfinite(sc)
        if fin.any() and gw.max() > 0:
            top_s = np.sort(sc[fin])[-200:]
            sc = np.where(fin, sc + GENRE_BOOST * max(top_s.std(), 1e-6) * np.minimum(gw[GEN], 1.0), sc)
    top = cap_top([i for i in np.argsort(-sc)[:max(300, 5 * k)] if np.isfinite(sc[i])], int(k), int(cap))
    fut_set = set(fut.tolist())
    hits = [i for i in top if i in fut_set]
    contrib = (w[:, None] * C[:, top]) if w is not None else None
    rows = []
    for r, i in enumerate(top):
        if ltr is not None:
            why, cvec = ltr_explain(ltr[int(i)], i, ctx)
        else:
            why = REASON[int(contrib[:, r].argmax())] if contrib is not None else (
                "nghệ sĩ bạn theo dõi, mới nhất" if a[i] > 0 else "bài mới nhất / hot nhất")
            cvec = contrib[:, r] if contrib is not None else None
        rows.append({"i": i, "why": why, "hit": i in fut_set, "genre_match": bool(gmatch[i]), "ctx": float(np.exp(craw[i])), "ctx_dims": [float(np.exp(x[i])) for x in cdim],
                     "crit": C[:, i], "contrib": cvec})
    info = {"uid": uid or "(trống)", "t": t, "ctx": ctx, "grp": grp, "n": n, "cf_src": cf_src, "w": w, "mm": mm,
            "hist": hist, "last": last, "a_art": a_art, "fut": fut, "hits": len(hits), "k": len(top),
            "model": "ltr" if ltr is not None else ("rule" if w is None else "weights"),
            "crit_short": CRIT_LTR_SHORT if ltr is not None else CRIT_SHORT}
    return rows, info

# ── cell 12
CSS = """
.dss-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}
.dss-card{border:1px solid #e3e3e8;border-radius:12px;overflow:hidden;background:#fff;color:#222;position:relative}
.dss-card img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;background:#eee}
.dss-body{padding:8px 10px 10px}
.dss-title{font-weight:600;font-size:13px;line-height:1.3;max-height:3.9em;overflow:hidden}
.dss-title a{color:#111;text-decoration:none}
.dss-meta{font-size:12px;color:#666;margin:3px 0 6px}
.dss-why{display:inline-block;font-size:11.5px;background:#eef3ff;color:#2a4ebd;border-radius:999px;padding:2px 8px}
.dss-hit{position:absolute;top:8px;left:8px;background:#16a34a;color:#fff;font-size:12px;font-weight:600;border-radius:6px;padding:2px 7px}
.dss-rank{position:absolute;top:8px;right:8px;background:rgba(0,0,0,.65);color:#fff;font-size:12px;border-radius:6px;padding:2px 7px}
.dss-bars{display:grid;grid-template-columns:62px 1fr;gap:2px 6px;font-size:10.5px;color:#555;margin-top:6px}
.dss-bar{height:7px;background:#f0f0f3;border-radius:4px;margin-top:3px}
.dss-bar>div{height:7px;border-radius:4px;background:#6b8afd}
.dss-box{border:1px solid #e3e3e8;border-radius:12px;padding:12px 14px;background:#fafafc;color:#222;font-size:13.5px}
.dss-box h4{margin:0 0 6px}
.dss-kpi{display:inline-block;margin-right:16px}
.dss-kpi b{font-size:20px}
"""


def esc(s):
    return html.escape(str(s))


def card(i, rank, why="", hit=False, crit=None, extra=""):
    vid = IIDX[i]
    age = max((sec(DATA_END) - PUB[i]) // 86400, 0)
    bars = ""
    if crit is not None:
        bars = '<div class="dss-bars">' + "".join(
            f'<span>{CRIT_SHORT[j]}</span><div class="dss-bar"><div style="width:{100 * float(np.clip(crit[j], 0, 1)):.0f}%"></div></div>'
            for j in range(len(crit))) + "</div>"
    return (f'<div class="dss-card">{"<span class=dss-hit>✅ đã nghe sau đó</span>" if hit else ""}'
            f'<span class="dss-rank">#{rank}</span>'
            f'<a href="https://www.youtube.com/watch?v={vid}" target="_blank"><img loading="lazy" src="https://i.ytimg.com/vi/{vid}/mqdefault.jpg"></a>'
            f'<div class="dss-body"><div class="dss-title"><a href="https://www.youtube.com/watch?v={vid}" target="_blank">{esc(items.title.iloc[i])}</a></div>'
            f'<div class="dss-meta">{esc(items.artist.iloc[i])} · {esc(items.genre.iloc[i])}{extra}</div>'
            f'{f"<span class=dss-why>{esc(why)}</span>" if why else ""}{bars}</div></div>')


def render_recs(rows, info):
    t = info["t"]
    cards = "".join(card(r["i"], k + 1, r["why"], r["hit"], r["crit"],
                         f' · ra {max((sec(t) - PUB[r["i"]]) // 86400, 0)} ngày trước') for k, r in enumerate(rows))
    return f'<div class="dss-grid">{cards}</div>'


def render_profile(info, strategy):
    c = info["ctx"]
    top_art = np.argsort(-info["a_art"])[:5]
    arts = ", ".join(f"{esc(ART_NAME[j])} ({int(info['a_art'][j])})" for j in top_art if info["a_art"][j] > 0) or "—"
    rec = info["hist"][np.argsort(-info["last"])[:5]] if len(info["hist"]) else []
    recent = "".join(f"<li>{esc(items.title.iloc[i][:70])} — <i>{esc(items.artist.iloc[i])}</i></li>" for i in rec) or "<li>—</li>"
    fut = "".join(f"<li>{esc(items.title.iloc[i][:70])} — <i>{esc(items.artist.iloc[i])}</i></li>" for i in info["fut"][:6]) or "<li>— (không có trong dữ liệu)</li>"
    w = info["w"]
    wtxt = (", ".join(f"{CRIT_SHORT[j]} {w[j]:.2f}" for j in range(len(w)) if w[j] > 0.005) if w is not None else "luật cố định")
    hol = HOL_NAME.get(c["holiday"], "ngày thường") if c["holiday"] else "ngày thường"
    nf = len(info["fut"])
    return f"""<div class="dss-box">
<h4>👤 {esc(info['uid'])}</h4>
<span class="dss-kpi">Nhánh <b>{GROUPS[info['grp']]}</b></span>
<span class="dss-kpi">Đã nghe <b>{info['n']}</b> bài</span>
<span class="dss-kpi">Trúng <b>{info['hits']}/{info['k']}</b> trong 7 ngày tới (user nghe {nf} bài đã có sẵn lúc gợi ý)</span>
<p>🕒 <b>{t_fmt(info['t'])}</b> · buổi <b>{DAYPART_NAME.get(c['daypart'], c['daypart'])}</b> ·
{'cuối tuần' if c['weekend'] == 'True' else 'ngày thường trong tuần'} · mùa {SEASON_NAME.get(c['season'], c['season'])} · dịp: <b>{esc(hol)}</b></p>
<p>⚙️ Chiến lược: <b>{esc(strategy)}</b> · trọng số: {wtxt}<br>CF: {esc(info['cf_src'])}</p>
<p>🎤 Nghệ sĩ quen: {arts}</p>
<details><summary>Nghe gần đây</summary><ul>{recent}</ul></details>
<details><summary>Thực tế user nghe trong 7 ngày sau — chỉ tính bài đã phát hành lúc gợi ý (để kiểm chứng)</summary><ul>{fut}</ul></details>
</div>"""


def t_fmt(t):
    return t.strftime("%H:00 %d/%m/%Y") + " (" + ["T2", "T3", "T4", "T5", "T6", "T7", "CN"][t.dayofweek] + ")"


def sample_users(date_str, hour, per=10, seed=0):
    """User mẫu cho từng nhánh: có lượt nghe bài mới trong 7 ngày sau thời điểm (để thấy ✅)."""
    st = sec(parse_time(date_str, hour))
    nh = np.bincount(E_U[E_FIRST < st], minlength=len(UIDX))
    fm = (E_FIRST >= st) & (E_FIRST < st + 7 * 86400) & (PUB[E_I] <= st)
    nf = np.bincount(E_U[fm], minlength=len(UIDX))
    rng = np.random.default_rng(seed)
    out = []
    for g, (lo, hi) in zip(GROUPS, [(0, 0), (1, 4), (5, 10 ** 9)]):
        cand = np.flatnonzero((nf >= 2) & (nh >= lo) & (nh <= hi))
        if len(cand):
            pick = rng.choice(cand, min(per, len(cand)), replace=False)
            pick = pick[np.argsort(-nf[pick])]
            out += [(f"{g} · {nh[c]} bài đã nghe · {nf[c]} bài sắp nghe · {UIDX[c]}", UIDX[c]) for c in pick]
    out.append(("user mới hoàn toàn (chưa có trong dữ liệu)", "user_moi"))
    return out


_t = time.time()
rows, info = recommend(sample_users("2026-10-15", 20)[0][1], "2026-10-15", 20)
print(f"thử gợi ý: {info['k']} bài, trúng {info['hits']} | {time.time() - _t:.1f}s (lần đầu nạp embedding + ngữ cảnh)")

# ── cell 14
# ── Lịch biên tập
PLAN = pd.read_csv(os.path.join(ED, "ke_hoach_dip_sap_toi.csv")) if os.path.exists(os.path.join(ED, "ke_hoach_dip_sap_toi.csv")) else pd.DataFrame()
VERIFY = pd.read_csv(os.path.join(ED, "kiem_chung_nam_sau.csv")) if os.path.exists(os.path.join(ED, "kiem_chung_nam_sau.csv")) else pd.DataFrame()
SLIFT_ALL, KW_ALL = context_lift(EV_S < sec(DATA_END))
ev_gen = GEN[EV_I[ok]]
dp_code = EV_C["daypart"][ok]
ct = np.zeros((len(GEN_NAMES), len(CTX_VALS["daypart"]))); np.add.at(ct, (ev_gen, dp_code), 1)
GEN_DP = pd.DataFrame(ct / ct.sum(0, keepdims=True) / (ct.sum(1, keepdims=True) / ct.sum()),
                      index=GEN_NAMES, columns=[DAYPART_NAME.get(v, v) for v in CTX_VALS["daypart"]])
GEN_DP = GEN_DP.loc[ct.sum(1) >= 0.01 * ct.sum()].round(2)
GEN_DP["nên đẩy vào"] = GEN_DP.idxmax(1)


def editorial(code, n=12, min_ev=30):
    name = HOL_NAME.get(code, code)
    j = CTX_VALS["holiday"].index(code) if code in CTX_VALS["holiday"] else None
    cards, note = "", ""
    if j is not None:
        lift = np.exp(SLIFT_ALL["holiday"][:, j])
        cand = np.flatnonzero((N_ITEM_EV >= min_ev) & (lift > 1.2))
        top = cand[np.argsort(-lift[cand])][:n]
        cards = "".join(card(i, r + 1, f"nghe trong dịp gấp {lift[i]:.1f}× ngày thường") for r, i in enumerate(top))
        kw = KW_ALL[KW_ALL["mã"] == code] if len(KW_ALL) else KW_ALL
        if len(kw):
            k_ = kw.iloc[0]
            note = (f"Bài có từ khoá dịp <b>{esc(name)}</b> trong tiêu đề ({k_['bài có từ khoá']} bài) được comment trong dịp "
                    f"<b>{k_['mức tăng (×)']}×</b> so với ngày thường → bài mới ra có từ khoá này nên lên lịch đúng dịp.")
    plan = PLAN[PLAN["dịp"] == name].drop(columns=[c for c in ["điểm"] if c in PLAN]) if len(PLAN) else pd.DataFrame()
    head = (f'<div class="dss-box"><h4>📅 {esc(name)}</h4>{note or "Chưa đủ dữ liệu từ khoá cho dịp này."}'
            f'<p>Danh sách dưới: bài đã có ≥ {min_ev} lượt, được nghe trong dịp nhiều hơn hẳn ngày thường (lịch sử 11/2024–10/2026).</p></div>')
    return head + f'<div class="dss-grid" style="margin-top:10px">{cards}</div>', plan


# ── Line-up & đối tác (bộ lọc nghệ sĩ thật như notebook 06)
KENH_TONG_HOP = ["Vie Channel - MUSIC", "YEAH1 MUSIC", "Gala Nhạc Việt", "Thuy Nga", "Làn Sóng Xanh", "STN Musiccollection",
                 "Thắm Dance Sports", "Musique de Salon", "QUỲNH THY SHOP", "NHẠC VIỆT 365", "PHỐ NHẠC VIỆT", "Nguyen Music",
                 "Trạm Nhạc 9x", "Tình Ca Nam Tiến", "Music For Souls", "ROCK & BALLAD 365", "COD Rock Ballad", "HD ROCK",
                 "TikTok Thailand Remix", "CORE Remix", "Nghiện Nhạc Tình", "An Nhiên -Tình Khúc Bất Hủ", "NHẠC TRỊNH TÂN THỜI",
                 "MP Melody", "MP Vibe", "Gió Melody", "Echo Flow", "Chạm Music Box", "Phương Mỹ Chi - Topic"]
KENH_AI_THEM = ["Suno Giai Điệu Việt", "Ngọc Bích Al", "DJBIAI", "AIDAS Official", "AIDAS 2 Official", "Nhuan Studio",
                "Alternate Universe Orchestra"]
_norm = lambda s: re.sub(r"[\W_]+", " ", unicodedata.normalize("NFC", str(s))).strip().lower()
AI_PAT = re.compile(r"(?<![a-zà-ỹ0-9])(?:ai|a\.i\.?|suno)(?![a-zà-ỹ0-9])", re.I)
AI_TITLE_PAT = re.compile(r"(?<![a-zà-ỹ0-9])(?:nhạc ai|ai cover|cover ai|ai music|music ai|by ai|bằng ai|ai thử nghiệm|"
                          r"ai version|ai remix|suno|a\.i\.?)(?![a-zà-ỹ0-9])|[\(\[\|]\s*ai\s*[\)\]\|]", re.I)
art_json = json.load(open(os.path.join(DATA, "artists.json"), encoding="utf-8"))
A = pd.DataFrame([r for r in art_json.values() if r.get("selected")]).set_index("channel_id")
A = A.loc[sorted(set(A.index) & set(items.channel_id))]
ai_share = items.groupby("channel_id").title.apply(lambda s: s.str.contains(AI_TITLE_PAT).mean())
nm = A.title.map(_norm)
drop = nm.isin({_norm(x) for x in KENH_TONG_HOP}) | nm.isin({_norm(x) for x in KENH_AI_THEM}) | \
       A.title.fillna("").str.contains(AI_PAT) | (ai_share.reindex(A.index).fillna(0) >= 0.25)
A = A[~drop].copy()
A["title"] = A.title.str.strip()
NA = len(A)
ACODE = pd.Index(A.index)
ea = ACODE.get_indexer(items.channel_id.to_numpy()[EV_I[ok]])
win = (ea >= 0) & (EV_S[ok] >= sec(DATA_END) - 365 * 86400)
fu = pd.DataFrame({"u": events.user_id.to_numpy()[ok][win], "a": ea[win], "i": EV_I[ok][win]}).drop_duplicates(["u", "i"])
c2 = fu.groupby(["u", "a"]).size()
c2 = c2[c2 >= 2].reset_index()
FU = pd.Index(c2.u.unique())
X = sp.csr_matrix((np.ones(len(c2), np.float32), (FU.get_indexer(c2.u), c2.a.to_numpy())), shape=(len(FU), NA)).tocsc()
COLS = [X[:, j].indices for j in range(NA)]
FANS = np.array([len(c) for c in COLS], float)
CO = (X.T @ X).toarray().astype(float)
LIFT = CO * X.shape[0] / np.maximum(np.outer(FANS, FANS), 1e-9)
A["fans"] = FANS
A["chi phí"] = np.maximum(1, np.round(np.sqrt(A.subscribers.fillna(0).astype(float)) / 10))
COST = A["chi phí"].to_numpy(float)
E_last, has_last, _, _ = emb_month(EMB_MONTHS[-1])
Eart = np.zeros((NA, E_last.shape[1])); ia = ACODE.get_indexer(items.channel_id.to_numpy())
np.add.at(Eart, ia[(ia >= 0) & has_last], E_last[(ia >= 0) & has_last])
Eart /= np.maximum(np.linalg.norm(Eart, axis=1, keepdims=True), 1e-9)
TASTE = Eart @ Eart.T
ART_LIST = A.sort_values("fans", ascending=False).title.tolist()
GENRES_A = sorted(A.genre.dropna().unique())
print(f"line-up: {NA} nghệ sĩ thật | {len(FU):,} fan (≥2 bài / 365 ngày)")


def lineup(budget, k, must=(), ban=(), need=()):
    name2j = {n: j for j, n in enumerate(A.title)}
    covered = np.zeros(X.shape[0], bool); chosen, spent, steps = [], 0.0, []

    def add(j, why):
        nonlocal spent
        gain = int((~covered[COLS[j]]).sum()); covered[COLS[j]] = True; chosen.append(j); spent += COST[j]
        steps.append({"nghệ sĩ": A.title.iloc[j], "thể loại": A.genre.iloc[j], "fan mới thêm": gain,
                      "fan tích luỹ": int(covered.sum()), "chi phí": COST[j], "chi phí tích luỹ": spent, "lý do": why})
    for n in must or []:
        if n in name2j and name2j[n] not in chosen:
            add(name2j[n], "bắt buộc")
    banned = {name2j[n] for n in (ban or []) if n in name2j}
    for g in need or []:
        if any(A.genre.iloc[j] == g for j in chosen):
            continue
        cand = [j for j in range(NA) if A.genre.iloc[j] == g and j not in chosen and j not in banned and spent + COST[j] <= budget]
        if cand:
            add(max(cand, key=lambda j: (~covered[COLS[j]]).sum() / COST[j]), f"cần thể loại {g}")
    while len(chosen) < k:
        best, bv = None, 0
        for j in range(NA):
            if j in chosen or j in banned or spent + COST[j] > budget:
                continue
            v = (~covered[COLS[j]]).sum() / COST[j]
            if v > bv:
                best, bv = j, v
        if best is None:
            break
        add(best, "nhiều fan mới / chi phí nhất")
    order = np.argsort(-A.subscribers.fillna(0).to_numpy(float))
    sub_sel, sp_ = [], 0.0
    for j in order:
        if len(sub_sel) < k and j not in banned and sp_ + COST[j] <= budget:
            sub_sel.append(j); sp_ += COST[j]
    sub_cov = len(np.unique(np.concatenate([COLS[j] for j in sub_sel]))) if sub_sel else 0
    return pd.DataFrame(steps), int(covered.sum()), spent, sub_cov


RI4 = 0.90
def _ahp(up):
    names = ["Mở rộng", "Tương hợp khán giả", "Hợp gu âm nhạc", "Quy mô"]
    M = np.ones((4, 4))
    for (a, b), v in up.items():
        i, j = names.index(a), names.index(b); M[i, j], M[j, i] = v, 1 / v
    vals, vecs = np.linalg.eig(M); kk = np.argmax(vals.real)
    w = np.abs(vecs[:, kk].real); return w / w.sum()


WP = {"mở rộng": _ahp({("Mở rộng", "Tương hợp khán giả"): 3, ("Mở rộng", "Hợp gu âm nhạc"): 3, ("Mở rộng", "Quy mô"): 2,
                        ("Tương hợp khán giả", "Hợp gu âm nhạc"): 1, ("Tương hợp khán giả", "Quy mô"): 1 / 2, ("Hợp gu âm nhạc", "Quy mô"): 1 / 2}),
      "an toàn": _ahp({("Mở rộng", "Tương hợp khán giả"): 1 / 3, ("Mở rộng", "Hợp gu âm nhạc"): 1 / 3, ("Mở rộng", "Quy mô"): 1,
                        ("Tương hợp khán giả", "Hợp gu âm nhạc"): 1, ("Tương hợp khán giả", "Quy mô"): 3, ("Hợp gu âm nhạc", "Quy mô"): 3})}


def partners(name, preset, w_custom, top=10, min_fans=100):
    if name not in set(A.title):
        return pd.DataFrame()
    x = int(np.flatnonzero(A.title.to_numpy() == name)[0])
    fx = set(COLS[x])
    new = np.array([len(set(COLS[j]) - fx) for j in range(NA)], float)
    comp = np.log(np.nan_to_num(LIFT[x], nan=1.0).clip(1e-3))
    crit = np.vstack([new, comp, TASTE[x], np.log1p(FANS)])
    cn = (crit - crit.min(1, keepdims=True)) / np.maximum(np.ptp(crit, 1, keepdims=True), 1e-9)
    w = np.array(w_custom if preset == "tuỳ chỉnh" else WP[preset], float); w = w / max(w.sum(), 1e-9)
    sc = w @ cn
    sc[x] = -np.inf; sc[FANS < min_fans] = -np.inf
    o = [j for j in np.argsort(-sc) if np.isfinite(sc[j])][:top]
    return pd.DataFrame({"đối tác": A.title.to_numpy()[o], "thể loại": A.genre.to_numpy()[o], "điểm": sc[o].round(3),
                         "fan mới mang lại": new[o].astype(int), "fan chung": CO[x, o].astype(int),
                         "lift (nghe chéo)": LIFT[x, o].round(2), "hợp gu": TASTE[x, o].round(2), "tổng fan": FANS[o].astype(int)})


def read_csv_safe(p):
    return pd.read_csv(p) if os.path.exists(p) else pd.DataFrame({"thông báo": [f"chưa có {os.path.relpath(p, PROC)}"]})


def round_df(df):
    return df.round(4) if len(df) else df

# ── cell 16
def ui_recommend(user_choice, date_str, hour, dp_o, we_o, hol_o, strategy, lam, cap, k, *ws):
    rows, info = recommend(user_choice, date_str, hour, dp_o, we_o, hol_o, strategy, list(ws), lam, cap, k)
    return render_profile(info, strategy), render_recs(rows, info)


def ui_samples(date_str, hour, seed):
    ch = sample_users(date_str, hour, seed=int(seed))
    return gr.Dropdown(choices=ch, value=ch[0][1])


def ui_compare(user_choice, date_str, hour, dp_o, we_o, hol_o, lam, cap, k):
    out = []
    for s in [STRATS[0], STRATS[1], STRATS[3], STRATS[4]]:
        rows, info = recommend(user_choice, date_str, hour, dp_o, we_o, hol_o, s, None, lam, cap, k)
        out.append({"chiến lược": s, "trúng trong 7 ngày tới": f"{info['hits']}/{info['k']}",
                    "số nghệ sĩ khác nhau": len({ART[r['i']] for r in rows}),
                    "tuổi trung vị bài (ngày)": int(np.median([max((sec(info['t']) - PUB[r['i']]) // 86400, 0) for r in rows])) if rows else 0})
    return pd.DataFrame(out)


hol_choices = [("tự động theo ngày", "tự động"), ("(không có dịp)", "(không)")] + [(HOL_NAME.get(h, h), h) for h in CTX_VALS["holiday"] if h]
init_users = sample_users("2026-10-15", 20)

with gr.Blocks(title="DSS âm nhạc", **({} if GR_MAJOR >= 6 else {"css": CSS})) as demo:
    gr.Markdown("# 🎵 Hệ hỗ trợ quyết định âm nhạc Việt — dữ liệu YouTube\n"
                "Gợi ý 3 tầng (LightGCN + AHP + ngữ cảnh) · Lịch biên tập dịp lễ · Line-up & đối tác hợp tác")
    with gr.Tab("🎧 Gợi ý cho người nghe"):
        with gr.Row():
            with gr.Column(scale=1, min_width=320):
                u = gr.Dropdown(choices=init_users, value=init_users[0][1], label="User (chọn mẫu hoặc gõ user_id)",
                                allow_custom_value=True, filterable=True)
                with gr.Row():
                    date = gr.Textbox(value="2026-10-15", label="Ngày (YYYY-MM-DD, 01–10/2026)")
                    hour = gr.Slider(0, 23, value=20, step=1, label="Giờ")
                with gr.Row():
                    seed = gr.Number(value=0, label="Bộ mẫu", precision=0, minimum=0)
                    b_s = gr.Button("🔄 Lấy user mẫu theo ngày")
                strat = gr.Radio(STRATS, value=STRATS[1], label="Chiến lược")
                with gr.Accordion("Ngữ cảnh (what-if)", open=True):
                    dp = gr.Dropdown(["tự động", "sang", "trua", "chieu", "toi", "khuya"], value="tự động", label="Buổi")
                    we = gr.Radio(["tự động", "ngày thường", "cuối tuần"], value="tự động", label="Ngày trong tuần")
                    ho = gr.Dropdown(hol_choices, value="tự động", label="Dịp lễ")
                    lam = gr.Slider(0, 8, value=0, step=0.5, label="λ — độ mạnh ngữ cảnh (0 = như kết quả hiệu chỉnh)")
                with gr.Accordion("Trọng số tuỳ chỉnh (chiến lược 'tuỳ chỉnh')", open=False):
                    ws = [gr.Slider(0, 1, value=float(W_FINAL[2, j]), step=0.05, label=c) for j, c in enumerate(CRIT)]
                with gr.Row():
                    cap = gr.Slider(1, 20, value=3, step=1, label="Tối đa bài / nghệ sĩ")
                    k = gr.Slider(5, 40, value=20, step=1, label="Số bài gợi ý")
                go = gr.Button("🎯 Gợi ý", variant="primary")
                cmp_btn = gr.Button("⚖️ So sánh 4 chiến lược cho user này")
            with gr.Column(scale=3):
                prof = gr.HTML()
                cmp_out = gr.Dataframe(label="So sánh chiến lược (cùng user, cùng thời điểm)", interactive=False)
                recs = gr.HTML()
        inputs = [u, date, hour, dp, we, ho, strat, lam, cap, k] + ws
        go.click(ui_recommend, inputs, [prof, recs])
        cmp_btn.click(ui_compare, [u, date, hour, dp, we, ho, lam, cap, k], cmp_out)
        b_s.click(ui_samples, [date, hour, seed], u)
        demo.load(ui_recommend, inputs, [prof, recs])

    with gr.Tab("📅 Lịch biên tập dịp lễ"):
        with gr.Row():
            _hc = [(HOL_NAME.get(h, h), h) for h in CTX_VALS["holiday"] if h]
            hsel = gr.Dropdown(_hc, value="tet" if "tet" in CTX_VALS["holiday"] else (_hc[0][1] if _hc else None), label="Dịp")
            hb = gr.Button("Xem kế hoạch", variant="primary")
        h_html = gr.HTML()
        h_plan = gr.Dataframe(label="Kế hoạch cho lần tới (notebook 05: bài tăng mạnh ở các năm trước)", interactive=False)
        gr.Markdown("### Mức tăng của bài có từ khoá dịp lễ (dữ liệu thật)")
        gr.Dataframe(value=KW_ALL.drop(columns="mã") if len(KW_ALL) else KW_ALL, interactive=False)
        gr.Markdown("### Thể loại × khung giờ (lift > 1: nghe nhiều hơn mức trung bình)")
        gr.Dataframe(value=GEN_DP.reset_index(names="thể loại"), interactive=False)
        if len(VERIFY):
            gr.Markdown("### Kiểm chứng năm sau (notebook 05)")
            gr.Dataframe(value=VERIFY.round(2), interactive=False)
        hb.click(editorial, hsel, [h_html, h_plan])

    with gr.Tab("🎤 Line-up & đối tác"):
        gr.Markdown(f"**{NA} nghệ sĩ thật** (đã loại kênh tổng hợp/show và kênh nhạc AI). "
                    "Chi phí ước lượng = √subscriber / 10 (1 triệu sub ≈ 100).")
        with gr.Row():
            with gr.Column(scale=1, min_width=300):
                bud = gr.Slider(10, int(COST.sum()), value=int(np.quantile(COST, .5) * 6), step=1, label="Ngân sách")
                kk = gr.Slider(1, 15, value=6, step=1, label="Số nghệ sĩ tối đa")
                must = gr.Dropdown(ART_LIST, multiselect=True, label="Bắt buộc có")
                ban = gr.Dropdown(ART_LIST, multiselect=True, label="Loại trừ")
                need = gr.Dropdown(GENRES_A, multiselect=True, label="Cần ít nhất 1 nghệ sĩ thể loại")
                lb = gr.Button("🧮 Tối ưu line-up", variant="primary")
            with gr.Column(scale=2):
                l_sum = gr.HTML()
                l_tab = gr.Dataframe(label="Line-up (thứ tự chọn)", interactive=False)

        def ui_lineup(b, kk_, must_, ban_, need_):
            df, cov, spent, sub = lineup(b, int(kk_), must_, ban_, need_)
            html_ = (f'<div class="dss-box"><span class="dss-kpi">Fan tiếp cận <b>{cov:,}</b></span>'
                     f'<span class="dss-kpi">Chi phí <b>{spent:.0f}</b> / {b}</span>'
                     f'<span class="dss-kpi">Nếu chọn theo subscriber: <b>{sub:,}</b> fan '
                     f'({(cov / max(sub, 1) - 1) * 100:+.0f}% nhờ tối ưu)</span></div>')
            return html_, df
        lb.click(ui_lineup, [bud, kk, must, ban, need], [l_sum, l_tab])
        gr.Markdown("---\n### Tìm đối tác hợp tác (AHP)")
        with gr.Row():
            px = gr.Dropdown(ART_LIST, value=ART_LIST[0], label="Nghệ sĩ X")
            pp = gr.Radio(["mở rộng", "an toàn", "tuỳ chỉnh"], value="mở rộng", label="Ưu tiên")
            pmin = gr.Slider(0, 2000, value=100, step=50, label="Đối tác tối thiểu bao nhiêu fan")
        with gr.Accordion("Trọng số tuỳ chỉnh", open=False):
            pw = [gr.Slider(0, 1, value=float(v), step=0.05, label=n)
                  for v, n in zip(WP["mở rộng"], ["Mở rộng (fan mới)", "Tương hợp khán giả", "Hợp gu âm nhạc", "Quy mô"])]
        pbtn = gr.Button("🤝 Gợi ý đối tác", variant="primary")
        p_tab = gr.Dataframe(interactive=False)
        pbtn.click(lambda n, p, m, *w: partners(n, p, list(w), min_fans=m), [px, pp, pmin] + pw, p_tab)

    with gr.Tab("📊 Kết quả đánh giá"):
        gr.Markdown("### Gợi ý 3 tầng (notebook 04) — HitRate@20, tháng 05–10/2026")
        gr.Dataframe(value=round_df(read_csv_safe(os.path.join(TT, "summary_report_months.csv"))), interactive=False)
        gr.Markdown("### Chênh lệch ghép cặp (KTC 95%)")
        gr.Dataframe(value=round_df(read_csv_safe(os.path.join(TT, "chenh_lech_ghep_cap.csv"))), interactive=False)
        gr.Markdown("### LightGCN (notebook 03) — Recall@20, user/bài trong đồ thị")
        gr.Dataframe(value=round_df(read_csv_safe(os.path.join(LG, "summary_report_months.csv"))), interactive=False)
        gr.Markdown("### Line-up (notebook 06): tham lam vs tối ưu ILP vs chọn theo subscriber")
        gr.Dataframe(value=round_df(read_csv_safe(os.path.join(LU, "so_sanh_lineup.csv"))), interactive=False)

launch_kw = {"css": CSS} if GR_MAJOR >= 6 else {}
if os.environ.get("DEMO_TEST") == "1":           # chạy thử tự động (không mở trình duyệt)
    demo.launch(prevent_thread_lock=True, quiet=True, **launch_kw)
elif IN_COLAB:                                   # Colab: link công khai *.gradio.live
    demo.launch(share=True, debug=False, **launch_kw)
else:                                            # máy cá nhân: http://127.0.0.1:7860, tự mở trình duyệt
    demo.launch(server_name="127.0.0.1", server_port=int(os.environ.get("PORT", 7860)), inbrowser=True, **launch_kw)

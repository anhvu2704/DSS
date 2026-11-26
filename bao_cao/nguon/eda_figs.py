"""Số liệu EDA + toàn bộ hình cho báo cáo (từ dữ liệu và kết quả thật). Ghi stats.json để script docx dùng."""
import os, json, glob
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = r"G:\My Drive\BIGDATA\data_music"
P = os.path.join(D, "processed")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fig")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 12, "axes.edgecolor": "black", "text.color": "black",
                     "axes.labelcolor": "black", "xtick.color": "black", "ytick.color": "black", "savefig.dpi": 200,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})
DARK, MID, LIGHT, BLUE, RED = "#2E86C1", "#F39C12", "#AED6F1", "#C0392B", "#C0392B"
GREEN, PURPLE, TEAL = "#27AE60", "#8E44AD", "#16A085"
S = {}


def save(name):
    plt.tight_layout(); plt.savefig(os.path.join(OUT, name), bbox_inches="tight"); plt.close()


vn = lambda x: f"{x:,.0f}".replace(",", ".")

# ───────── dữ liệu
ev = pd.read_parquet(os.path.join(P, "events_clean.parquet"), columns=["user_id", "video_id", "ts", "source", "daypart", "dow", "weekend", "month", "season", "holiday", "text_len"])
it = pd.read_parquet(os.path.join(P, "items.parquet"), columns=["video_id", "channel_id", "artist", "genre", "published_at", "views_at_crawl", "duration_s",
                                                               "is_karaoke", "is_cover", "is_remix", "is_live", "is_official", "is_lyric"]).set_index("video_id")
ev["ts_vn"] = ev.ts.dt.tz_convert("Asia/Ho_Chi_Minh")
S["n_events"] = len(ev); S["n_comment"] = int((ev.source == "comment").sum()); S["n_playlist"] = int((ev.source == "playlist").sum())
S["n_users"] = int(ev.user_id.nunique()); S["n_items_active"] = int(ev.video_id.nunique()); S["n_items"] = len(it)
S["n_channels"] = int(it.channel_id.nunique())
pairs = ev.drop_duplicates(["user_id", "video_id"])
S["n_pairs"] = len(pairs)
S["density"] = S["n_pairs"] / (S["n_users"] * S["n_items"])
up = pairs.groupby("user_id").size(); ip = pairs.groupby("video_id").size()
S["user_q"] = {str(q): float(up.quantile(q)) for q in [.5, .75, .9, .99]}; S["user_mean"] = float(up.mean())
S["user_share"] = {"1": float((up == 1).mean()), "2-4": float(((up >= 2) & (up <= 4)).mean()), "5-9": float(((up >= 5) & (up <= 9)).mean()), "10+": float((up >= 10).mean())}
S["users_10plus"] = int((up >= 10).sum())
S["item_q"] = {str(q): float(ip.quantile(q)) for q in [.5, .75, .9, .99]}; S["item_mean"] = float(ip.mean())
top1 = ip.sort_values(ascending=False); S["top1pct_item_share"] = float(top1.head(max(1, len(top1) // 100)).sum() / top1.sum())
S["n_artist_fans_multi"] = None

# raw
rc = pd.read_parquet(os.path.join(P, "raw_comments.parquet"), columns=["comment_id"]); S["raw_comments"] = len(rc); del rc
S["raw_playlists"] = int(pd.read_parquet(os.path.join(P, "raw_playlists.parquet"), columns=["playlist_id"]).shape[0])
S["raw_pl_items"] = int(pd.read_parquet(os.path.join(P, "raw_pl_items.parquet"), columns=["video_id"]).shape[0])
S["raw_pl_users"] = int(pd.read_parquet(os.path.join(P, "raw_pl_users.parquet"), columns=["user_id"]).shape[0])
S["spam"] = pd.read_csv(os.path.join(P, "spam_report.csv"), index_col=0).to_dict("index")
S["cfg"] = json.load(open(os.path.join(P, "config.json"), encoding="utf-8"))

# mẫu dữ liệu (ẩn danh user)
smp = ev.sample(6, random_state=3)[["user_id", "video_id", "ts_vn", "source", "daypart", "weekend", "season", "holiday"]].copy()
smp["user_id"] = smp.user_id.str[:6] + "…"; smp["ts_vn"] = smp.ts_vn.dt.strftime("%d/%m/%Y %H:%M")
S["sample_events"] = smp.astype(str).values.tolist()
si = it.reset_index().sample(5, random_state=7)[["video_id", "artist", "genre", "published_at", "views_at_crawl"]].copy()
si["published_at"] = pd.to_datetime(si.published_at).dt.strftime("%d/%m/%Y"); si["views_at_crawl"] = si.views_at_crawl.map(lambda x: vn(x) if pd.notna(x) else "")
S["sample_items"] = si.astype(str).values.tolist()

# E1. theo tháng
m = ev.assign(mm=ev.ts_vn.dt.strftime("%Y-%m")).groupby(["mm", "source"]).size().unstack(fill_value=0)
S["events_before_window"] = int(m[m.index < "2024-11"].sum().sum())
m = m[(m.index >= "2024-11") & (m.index <= "2026-10")]
fig, ax = plt.subplots(figsize=(9, 3.4))
ax.bar(m.index, m.get("comment", 0), color="#2E86C1", label="Bình luận")
ax.bar(m.index, m.get("playlist", 0), bottom=m.get("comment", 0), color="#F39C12", label="Thêm playlist")
ax.set_ylabel("Số sự kiện"); ax.tick_params(axis="x", rotation=60, labelsize=9); ax.legend()
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: vn(v)))
save("e1_theo_thang.png")
S["month_max"] = [m.sum(1).idxmax(), int(m.sum(1).max())]; S["month_min"] = [m.sum(1).idxmin(), int(m.sum(1).min())]

# E2. phân bố người / bài
fig, ax = plt.subplots(1, 2, figsize=(9, 3.3))
for a, s_, t in [(ax[0], up, "Số bài / người nghe"), (ax[1], ip, "Số người nghe / bài")]:
    vc = s_.value_counts().sort_index()
    a.loglog(vc.index, vc.values, "o", ms=3, color="#2E86C1" if a is ax[0] else "#C0392B"); a.set_xlabel(t + " (log)"); a.set_ylabel("Số lượng (log)")
save("e2_phan_bo.png")

# E3. buổi × thứ
order_dp = ["sang", "trua", "chieu", "toi", "khuya"]
hm = ev.groupby(["dow", "daypart"]).size().unstack()[order_dp]
hm = hm / hm.values.sum() * 100
fig, ax = plt.subplots(figsize=(7, 3.6))
im = ax.imshow(hm.values, cmap="YlOrRd", aspect="auto")
ax.set_xticks(range(5), ["Sáng", "Trưa", "Chiều", "Tối", "Khuya"]); ax.set_yticks(range(7), ["T2", "T3", "T4", "T5", "T6", "T7", "CN"])
for i in range(7):
    for j in range(5):
        ax.text(j, i, f"{hm.values[i, j]:.1f}", ha="center", va="center", fontsize=9, color="white" if hm.values[i, j] > hm.values.max() * .6 else "black")
plt.colorbar(im, ax=ax, label="% sự kiện")
save("e3_buoi_thu.png")
dps = ev.daypart.value_counts(normalize=True); S["daypart_share"] = {k: float(v) for k, v in dps.items()}
S["weekend_share"] = float(ev.weekend.astype(str).eq("True").mean())
S["holiday_share"] = float((ev.holiday.astype(str) != "").mean())

# E4. thể loại
g_cat = it.genre.value_counts(normalize=True) * 100
g_ev = it.genre.reindex(ev.video_id).value_counts(normalize=True) * 100
gg = pd.DataFrame({"Danh mục bài": g_cat, "Sự kiện": g_ev}).fillna(0).sort_values("Sự kiện")
fig, ax = plt.subplots(figsize=(8, 4.2))
y = np.arange(len(gg)); ax.barh(y - .2, gg["Danh mục bài"], .4, color="#F5B041", label="% số bài"); ax.barh(y + .2, gg["Sự kiện"], .4, color="#2E86C1", label="% sự kiện")
ax.set_yticks(y, gg.index); ax.set_xlabel("%"); ax.legend(loc="lower right")
save("e4_the_loai.png")
S["genre_table"] = [[g, round(gg.loc[g, "Danh mục bài"], 1), round(gg.loc[g, "Sự kiện"], 1)] for g in gg.index[::-1]]

# E5. top kênh
tc = it.artist.reindex(ev.video_id).value_counts().head(12)[::-1]
fig, ax = plt.subplots(figsize=(8, 4))
ax.barh(tc.index, tc.values, color=plt.cm.viridis(np.linspace(0.2, 0.85, len(tc)))); ax.set_xlabel("Số sự kiện")
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: vn(v)))
save("e5_top_kenh.png")
S["top_channels"] = [[a, int(v)] for a, v in tc[::-1].items()]

# E6. tuổi bài khi tương tác lần đầu
pub = pd.to_datetime(it.published_at, utc=True).reindex(pairs.video_id)
age = ((pd.to_datetime(pairs.ts, utc=True).reset_index(drop=True) - pub.reset_index(drop=True)).dt.total_seconds() / 86400).to_numpy(float)
age = age[np.isfinite(age) & (age >= 0)]
S["age_q"] = {"le1": float((age <= 1).mean()), "le7": float((age <= 7).mean()), "le30": float((age <= 30).mean()), "gt365": float((age > 365).mean()), "median": float(np.median(age))}
bins = [0, 1, 3, 7, 14, 30, 90, 180, 365, 10000]
lab = ["≤1", "1–3", "3–7", "7–14", "14–30", "30–90", "90–180", "180–365", ">365"]
h, _ = np.histogram(age, bins=bins)
fig, ax = plt.subplots(figsize=(8, 3.3))
ax.bar(lab, h / h.sum() * 100, color=["#C0392B"] * 3 + ["#5DADE2"] * 6); ax.set_xlabel("Tuổi bài khi người nghe tương tác lần đầu (ngày)"); ax.set_ylabel("% cặp (người, bài)")
save("e6_tuoi_bai.png")

# E7. spam
sp = pd.read_csv(os.path.join(P, "spam_report.csv"), index_col=0).drop("CÒN LẠI")
names = {"1_khong_author": "Thiếu tác giả", "2_ngoai_cua_so": "Ngoài khoảng thời gian", "3_ngoai_catalog": "Ngoài danh mục", "4_chu_kenh_nghe_si": "Chủ kênh / nghệ sĩ",
         "5_link_sdt_quang_cao": "Link, SĐT, quảng cáo", "6_copy_paste": "Sao chép nội dung", "7_bot_burst": "Bot dồn dập", "8_qua_nhieu_video": "Quá nhiều video"}
sp.index = [names.get(i, i) for i in sp.index]; sp = sp.sort_values("bị loại")
fig, ax = plt.subplots(figsize=(8, 3.3))
ax.barh(sp.index, sp["bị loại"], color="#E67E22")
for i, v in enumerate(sp["bị loại"]):
    ax.text(v + 400, i, vn(v), va="center", fontsize=10)
ax.set_xlabel("Số bình luận bị loại"); ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: vn(v)))
save("e7_spam.png")

# E8. so sánh cách chia (baseline nghệ sĩ quen)
sc = pd.read_csv(os.path.join(P, "splits", "split_comparison.csv"))
b = sc[sc["mô hình"] == "Nghệ sĩ quen + phổ biến"].copy()
lab_s = {"A_thang10_5core": "Tháng 10, lọc 5-core", "A_thang10_u2": "Tháng 10, user ≥2", "B_2thang": "2 tháng cuối", "D_user_7_1_2": "Chia theo user 7/1/2",
         "E_leave_last_out": "Để lại bài cuối", "R_ngau_nhien": "Ngẫu nhiên", "C_cuon_chieu (T5–10, tổng)": "Cuốn chiếu (chọn)"}
b["tên"] = b["cách chia"].map(lab_s)
S["splits"] = b[["tên", "Recall@20", "% lịch sử xảy ra SAU mốc user", "% cạnh test xảy ra TRƯỚC tương tác cuối trong lịch sử", "user test"]].round(3).values.tolist()
pop = sc[sc["mô hình"] == "Phổ biến (toàn lịch sử)"].set_index("cách chia")["Recall@20"]
pop2 = sc[sc["mô hình"] == "Phổ biến đến mốc"].set_index("cách chia")["Recall@20"]
S["split_leak"] = [[lab_s[k], round(float(pop[k]), 3), round(float(pop2[k]), 3)] for k in pop.index]

# ───────── LightGCN: đường cong train
tu = pd.read_csv(os.path.join(P, "lightgcn", "tuning.csv"))
hlc = "half_life" if "half_life" in tu else tu.columns[1]
fig, ax = plt.subplots(figsize=(7.5, 3.5))
for hv, sty in zip(sorted(tu[hlc].astype(str).unique()), ["-o", "--s", ":^"]):
    d_ = tu[tu[hlc].astype(str) == hv].groupby("epoch")["recall"].mean() if "recall" in tu else tu[tu[hlc].astype(str) == hv].groupby("epoch").iloc[:, -1].mean()
    lbl = "không suy giảm" if hv in ("nan", "None", "none", "0", "0.0") else f"half-life {float(hv):.0f} ngày"
    ax.plot(d_.index, d_.values, sty, color="#7F8C8D" if "không" in lbl else ("#C0392B" if "60" in lbl else "#2E86C1"), label=lbl)
ax.set_xlabel("Epoch"); ax.set_ylabel("Recall@20 TB (tháng 01–04)"); ax.legend()
save("t1_lightgcn_epoch.png")
S["tuning_cols"] = list(tu.columns)

# LightGCN theo tháng (từ log huấn luyện)
months = ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10"]
lg_month = {"Nghệ sĩ quen": [.2883, .2324, .3455, .2626, .3119, .2915, .2150, .2833, .4254, .3042],
            "LightGCN": [.3161, .2673, .3964, .3073, .3336, .3228, .2849, .3210, .4878, .4105],
            "LightGCN động": [.3492, .2999, .4332, .3398, .3620, .3565, .3464, .4058, .5334, .4544]}
S["lg_month"] = lg_month
fig, ax = plt.subplots(figsize=(8, 3.4))
for k, sty, c in [("Nghệ sĩ quen", ":^", "#F39C12"), ("LightGCN", "--s", "#2E86C1"), ("LightGCN động", "-o", "#C0392B")]:
    ax.plot([f"{x}/2026" for x in months], lg_month[k], sty, color=c, label=k)
ax.axvspan(-0.5, 3.5, color="#FDF2E9", zorder=0); ax.text(1.5, 0.52, "tháng chỉnh tham số", ha="center", fontsize=10)
ax.set_ylabel("Recall@20"); ax.tick_params(axis="x", rotation=45, labelsize=9); ax.legend(loc="lower right")
save("t2_lightgcn_thang.png")
ws = pd.read_csv(os.path.join(P, "lightgcn", glob.glob(os.path.join(P, "lightgcn", "window_stats_*.csv"))[0].split(os.sep)[-1]))
S["window"] = ws.values.tolist()

# ───────── hiệu chỉnh trọng số & λ
hc = pd.read_csv(os.path.join(P, "three_tier", "hieu_chinh_trong_so.csv"))
hc["w"] = hc.hit * hc.n
agg = hc.groupby(["nhánh", "set"])[["w", "n"]].sum(); sc_ = (agg.w / agg.n).unstack(0)
fig, ax = plt.subplots(figsize=(7.5, 3.4))
for i, g in enumerate(["mới", "ít", "đủ"]):
    v = sc_[g].dropna().values
    ax.scatter(np.random.default_rng(i).normal(i, .07, len(v)), v, s=10, color=["#F5B041", "#5DADE2", "#58D68D"][i], edgecolor="white", linewidth=.3, alpha=.8)
    ax.scatter([i], [sc_.loc[0, g]], marker="D", color="#8E44AD", s=55, label="AHP chuyên gia" if i == 0 else None, zorder=3)
    ax.scatter([i], [v.max()], marker="*", color="#C0392B", s=170, label="bộ được chọn" if i == 0 else None, zorder=3)
ax.set_xticks(range(3), ["Nhánh mới", "Nhánh ít", "Nhánh đủ"]); ax.set_ylabel("HitRate@20 (tháng 01–04)"); ax.legend(loc="lower right")
save("t3_hieu_chinh.png")
S["calib"] = {g: [float(sc_.loc[0, g]), float(sc_[g].max()), float(sc_[g].median()), int(sc_[g].notna().sum())] for g in ["mới", "ít", "đủ"]}

la = pd.read_csv(os.path.join(P, "three_tier", "chon_lambda.csv")); la["w"] = la.hit * la.n
lc = (la.groupby(["lam", "nhánh"]).w.sum() / la.groupby(["lam", "nhánh"]).n.sum()).unstack()
fig, ax = plt.subplots(figsize=(7, 3.2))
for g, sty, c in [("mới", ":^", "#F39C12"), ("ít", "--s", "#2E86C1"), ("đủ", "-o", "#C0392B")]:
    ax.plot(lc.index.astype(str), lc[g], sty, color=c, label=f"Nhánh {g}")
ax.set_xlabel("λ (độ mạnh ngữ cảnh)"); ax.set_ylabel("HitRate@20 (tháng 01–04)"); ax.legend()
save("t4_lambda.png")
S["lambda"] = lc.round(4).reset_index().values.tolist()

# ───────── mô hình xếp hạng: theo tháng
rp = pd.concat([pd.read_parquet(f, columns=["system", "hit", "month", "nhánh", "daypart", "weekend", "holiday", "bài_mới", "so_bai_user"]) for f in sorted(glob.glob(os.path.join(P, "three_tier_ltr", "report_*.parquet")))])
mt = rp.groupby(["month", "system"]).hit.mean().unstack()
show = {"Nghệ sĩ quen → bài mới": (":^", "#F39C12"), "3 tầng · AHP chuyên gia": ("-.d", "#27AE60"), "3 tầng · hiệu chỉnh": ("--s", "#2E86C1"), "LTR · ngữ cảnh cá nhân": ("-o", "#C0392B")}
rename = {"LTR · ngữ cảnh cá nhân": "Mô hình xếp hạng ngữ cảnh", "3 tầng · hiệu chỉnh": "Ba tầng – hiệu chỉnh", "3 tầng · AHP chuyên gia": "Ba tầng – AHP chuyên gia", "Nghệ sĩ quen → bài mới": "Nghệ sĩ quen → bài mới"}
fig, ax = plt.subplots(figsize=(8, 3.4))
for k, (sty, c) in show.items():
    ax.plot([x[5:] + "/2026" for x in mt.index], mt[k], sty, color=c, label=rename[k])
ax.set_ylabel("HitRate@20"); ax.legend(fontsize=10, ncol=2, loc="upper left")
save("t5_xephang_thang.png")
S["ltr_month"] = {rename[k]: [round(float(v), 4) for v in mt[k]] for k in show}
S["ltr_month_idx"] = list(mt.index)
S["queries_month"] = rp[rp.system == "LTR · ngữ cảnh cá nhân"].groupby("month").size().astype(int).to_dict()
# theo số bài đã nghe & buổi
r2 = rp[rp.system.isin(show)].copy()
r2["nhóm"] = pd.cut(r2.so_bai_user, [-1, 0, 4, 19, 99, 1e9], labels=["0", "1–4", "5–19", "20–99", "≥100"])
gb = r2.groupby(["nhóm", "system"], observed=True).hit.mean().unstack()[list(show)]
S["by_hist"] = [[str(i)] + [round(float(v), 3) for v in row] for i, row in gb.iterrows()]
dpn = {"sang": "Sáng", "trua": "Trưa", "chieu": "Chiều", "toi": "Tối", "khuya": "Khuya"}
gd = r2.groupby(["daypart", "system"]).hit.mean().unstack()[list(show)].reindex(order_dp)
S["by_daypart"] = [[dpn[i]] + [round(float(v), 3) for v in row] for i, row in gd.iterrows()]
gw = r2.groupby(["weekend", "system"]).hit.mean().unstack()[list(show)]
S["by_weekend"] = [["Cuối tuần" if str(i) == "True" else "Ngày thường"] + [round(float(v), 3) for v in row] for i, row in gw.iterrows()]

# đặc trưng quan trọng
im_ = pd.read_csv(os.path.join(P, "three_tier_ltr", "muc_quan_trong_dac_trung.csv"), index_col=0)["gain"].sort_values(ascending=False).head(15)[::-1]
VN = {"log_tuoi_bai": "Tuổi bài (log)", "do_moi": "Độ mới", "hot": "Độ hot 30 ngày", "the_loai": "Thể loại bài", "ngu_canh_cuoi_tuan": "Hợp ngày trong tuần (chung)",
      "moi_quen": "Bài mới của nghệ sĩ quen", "ngu_canh_mua": "Hợp mùa (chung)", "ngu_canh_dip_le": "Hợp dịp lễ (chung)", "log_pho_bien": "Độ phổ biến (log)",
      "ti_le_nghe_si": "Tỉ lệ nghệ sĩ trong lịch sử", "quen": "Nghệ sĩ quen", "cf": "Liên quan CF (LightGCN)", "nghe_si_gan_day": "Nghe nghệ sĩ gần đây",
      "so_thich_bai_moi_x_do_moi": "Sở thích bài mới × độ mới", "so_thich_bai_moi": "Sở thích bài mới", "gu_the_loai": "Gu thể loại", "ngu_canh_buoi": "Hợp buổi (chung)"}
ctxf = {"ngu_canh_cuoi_tuan", "ngu_canh_mua", "ngu_canh_dip_le", "ngu_canh_buoi"}
fig, ax = plt.subplots(figsize=(8, 4.4))
ax.barh([VN.get(i, i) for i in im_.index], im_.values * 100, color=["#E67E22" if i in ctxf else "#2E86C1" for i in im_.index])
ax.set_xlabel("% tổng gain (cam: đặc trưng ngữ cảnh, xanh: đặc trưng khác)")
save("t6_dac_trung.png")
S["imp_top"] = [[VN.get(i, i), round(float(v) * 100, 2)] for i, v in im_[::-1].items()]

# hợp tác: views
S["views_total"] = float(it.views_at_crawl.sum())
json.dump(S, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print("ok", sorted(os.listdir(OUT)))
print({k: S[k] for k in ["n_events", "n_comment", "n_playlist", "n_users", "n_items_active", "n_pairs", "density", "user_mean", "user_share", "item_mean", "top1pct_item_share", "age_q", "raw_comments", "raw_playlists", "raw_pl_items", "raw_pl_users", "month_max", "month_min", "weekend_share", "holiday_share"]})
print(S["tuning_cols"], S["calib"], S["queries_month"])

"""Vẽ hình cho báo cáo từ kết quả thật trong processed/ (chữ đen, Times New Roman)."""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

P = r"G:\My Drive\BIGDATA\data_music\processed"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fig")
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 12, "axes.edgecolor": "black", "text.color": "black",
                     "axes.labelcolor": "black", "xtick.color": "black", "ytick.color": "black", "savefig.dpi": 200,
                     "axes.spines.top": False, "axes.spines.right": False})
GRAY = ["#d9d9d9", "#a6a6a6", "#737373", "#404040", "#1f4e79", "#2e75b6"]


def save(name):
    plt.tight_layout(); plt.savefig(os.path.join(OUT, name), bbox_inches="tight"); plt.close()


# H1. LightGCN (notebook 03)
lg = pd.read_csv(os.path.join(P, "lightgcn", "summary_report_months.csv"))
fig, ax = plt.subplots(figsize=(7, 3.2))
ax.barh(lg["mô hình"], lg["Recall@20"], color=["#BDC3C7", "#F5B041", "#F39C12", "#5DADE2", "#C0392B"][:len(lg)])
for i, v in enumerate(lg["Recall@20"]):
    ax.text(v + 0.005, i, f"{v:.3f}", va="center")
ax.set_xlabel("Recall@20 (tháng 05–10/2026)"); ax.invert_yaxis(); ax.set_xlim(0, 0.5)
save("h1_lightgcn.png")

# H2. HitRate theo nhánh — 4 hệ chính (notebook 04b)
s = pd.read_csv(os.path.join(P, "three_tier_ltr", "summary_report_months.csv")).set_index("hệ thống")
ren = {"Nghệ sĩ quen → bài mới": "Nghệ sĩ quen → bài mới", "3 tầng · AHP chuyên gia": "Ba tầng – AHP chuyên gia",
       "3 tầng · hiệu chỉnh": "Ba tầng – hiệu chỉnh", "LTR · ngữ cảnh cá nhân": "Mô hình xếp hạng ngữ cảnh"}
cols = ["Hit — mới", "Hit — ít", "Hit — đủ", "Hit — bài mới ra", "Hit — bài cũ"]
lab = ["User mới", "Ít lịch sử", "Đủ lịch sử", "Bài mới ra", "Bài cũ"]
x = np.arange(len(cols)); w = 0.2
fig, ax = plt.subplots(figsize=(8, 3.6))
for k, (nm, short) in enumerate(ren.items()):
    ax.bar(x + (k - 1.5) * w, s.loc[nm, cols], w, label=short, color=["#F5B041", "#58D68D", "#5DADE2", "#C0392B"][k])
ax.set_xticks(x, lab); ax.set_ylabel("HitRate@20"); ax.set_ylim(0, 0.8); ax.legend(frameon=False, fontsize=10, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.12))
save("h2_hitrate_nhanh.png")

# H3. Hệ số hiệu dụng ngữ cảnh (SHAP)
hs = pd.read_csv(os.path.join(P, "three_tier_ltr", "he_so_ngu_canh.csv"), index_col=0)
row = hs.loc["tất cả"].drop("nền").sort_values()
fig, ax = plt.subplots(figsize=(7, 3))
ax.barh(row.index, row.values, color=["#8E44AD" if "cá nhân" in i else "#16A085" for i in row.index])
for i, v in enumerate(row.values):
    ax.text(v + 0.05, i, f"{v:.2f}%", va="center")
ax.set_xlabel(f"% tổng |SHAP| (phần nền chiếm {hs.loc['tất cả', 'nền']:.1f}%)")
save("h3_shap_ngucanh.png")

# H4. Mức tăng của nhóm bài có từ khoá dịp lễ
kw = pd.DataFrame({"dịp": ["Valentine", "Vu Lan", "Trung thu", "30/4–1/5", "Tết Nguyên đán", "Quốc khánh", "Giáng sinh",
                           "Quốc tế Phụ nữ", "Nhà giáo", "Phụ nữ VN", "Tết dương lịch"],
                   "x": [15.94, 9.86, 4.58, 3.18, 3.12, 2.81, 2.58, 2.36, 1.11, 1.02, 1.00]}).sort_values("x")
fig, ax = plt.subplots(figsize=(7, 3.4))
ax.barh(kw["dịp"], kw["x"], color=["#C0392B" if v >= 5 else ("#E67E22" if v >= 2 else "#BDC3C7") for v in kw["x"]])
for i, v in enumerate(kw["x"]):
    ax.text(v + 0.2, i, f"×{v:.2f}", va="center")
ax.set_xlabel("Số lần nghe trong dịp so với ngày thường"); ax.set_xlim(0, 18)
save("h4_tukhoa_dipe.png")

# H5. Kiến trúc hệ thống (sơ đồ khối)
fig, ax = plt.subplots(figsize=(8.5, 3.0)); ax.axis("off")
boxes = [(0.02, "Dữ liệu YouTube\n(comment, playlist)\n3,78 triệu sự kiện"), (0.215, "Tiền xử lý\nlọc spam 8 luật\n+ ngữ cảnh thời gian"),
         (0.41, "LightGCN\n+ trọng số động\n(gu người nghe)"), (0.605, "Tầng ứng viên\n3 cách chấm\n(AHP, hiệu chỉnh,\nluật)"),
         (0.80, "Xếp hạng LightGBM\nLambdaRank\n31 đặc trưng")]
for x0, t in boxes:
    ax.add_patch(plt.Rectangle((x0, 0.35), 0.17, 0.5, fc="#EBF5FB", lw=1.2, ec="#2E86C1"))
    ax.text(x0 + 0.085, 0.6, t, ha="center", va="center", fontsize=10.5)
for x0, _ in boxes[:-1]:
    ax.annotate("", xy=(x0 + 0.195, 0.6), xytext=(x0 + 0.172, 0.6), arrowprops=dict(arrowstyle="->", lw=1.2))
for x0, t in [(0.215, "Lịch biên tập dịp lễ"), (0.41, "Gợi ý hợp tác nghệ sĩ"), (0.80, "Web DSS\n(what-if, realtime)")]:
    ax.add_patch(plt.Rectangle((x0, 0.02), 0.17, 0.2, fc="#FEF5E7", lw=1, ec="#E67E22", ls="--"))
    ax.text(x0 + 0.085, 0.12, t, ha="center", va="center", fontsize=10)
    ax.annotate("", xy=(x0 + 0.085, 0.22), xytext=(x0 + 0.085, 0.35), arrowprops=dict(arrowstyle="->", lw=1))
save("h5_kientruc.png")
print(sorted(os.listdir(OUT)))

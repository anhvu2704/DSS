# Hệ hỗ trợ ra quyết định (DSS) cho nền tảng âm nhạc Việt

Dữ liệu là bình luận và playlist YouTube của 133 kênh âm nhạc Việt, từ 11/2024 đến 10/2026. Dự án gồm ba phân hệ:

1. **Gợi ý bài hát theo ngữ cảnh.** Mô hình đồ thị LightGCN học gu người nghe. Hệ ba tầng kết hợp AHP. Mô hình xếp hạng LightGBM LambdaRank học thêm ngữ cảnh cá nhân.
2. **Lịch biên tập theo dịp lễ.** Cho biết bài và chủ đề nào được nghe tăng mạnh vào dịp nào.
3. **Gợi ý hợp tác nghệ sĩ.** Nghệ sĩ A nên feat với ai để có thêm nhiều khán giả mới nhất.

Tất cả được đưa lên một **web DSS** chạy trên máy cá nhân. Web cho phép thử phương án (what-if) và mô phỏng người dùng mới theo thời gian thực.

| Kết quả chính (tháng 05–10/2026) | Giá trị |
|---|---|
| Mô hình xếp hạng ngữ cảnh: HitRate@20, trên 549.618 truy vấn | **56,0%** |
| So với hệ ba tầng tốt nhất | +6,6 điểm % (có ý nghĩa thống kê) |
| LightGCN có trọng số thời gian: Recall@20 | 43,0%, cao hơn LightGCN thường 5,2 điểm % |

---

## 1. Cấu trúc thư mục

```
BIGDATA/
├── README.md                     ← file này
├── DSS_plan.md                   ← kế hoạch thiết kế 3 phân hệ DSS
├── crawl_music.py                ← code thu thập dữ liệu (YouTube Data API)
├── yt_api.py                     ← client API dùng chung, xoay vòng nhiều key
├── run_music_crawl.py            ← chạy toàn bộ các bước crawl theo thứ tự (chạy tiếp được)
├── api_keys.txt                  ← ⚠️ KHOÁ API RIÊNG – KHÔNG chia sẻ, không đưa lên Git
├── colab/                        ← các notebook xử lý – huấn luyện – đánh giá
│   ├── HUONG_DAN_CHAY.md         ← hướng dẫn chạy notebook trên Colab / Kaggle
│   ├── 01_eda_tien_xu_ly.ipynb
│   ├── 02_chia_du_lieu.ipynb
│   ├── 03_lightgcn_cuon_chieu(_kaggle).ipynb
│   ├── 04_ba_tang_ngu_canh_ahp(_kaggle).ipynb
│   ├── 04b_mo_hinh_ngu_canh_ca_nhan(_kaggle).ipynb
│   ├── 05_lich_bien_tap_dip_le.ipynb
│   ├── 06_lineup_nghe_si.ipynb
│   └── 07_giao_dien_demo.ipynb   ← bản Colab của giao diện Gradio (link công khai)
├── demo/                         ← ứng dụng demo chạy trên máy cá nhân
│   ├── requirements.txt
│   ├── app_dss.py                ← bộ máy gợi ý + giao diện Gradio (cổng 7860)
│   ├── chay_demo.bat
│   └── web_dss/                  ← web DSS tự xây dựng (cổng 8000) – DÙNG ĐỂ DEMO
│       ├── server.py
│       ├── chay_web.bat
│       └── static/ (index.html, app.css, app.js)
├── data_music/                   ← dữ liệu (thô + đã xử lý)
│   ├── artists.json, channels.json, videos.json …   (dữ liệu thô từ crawl)
│   └── processed/                ← dữ liệu sạch + kết quả mô hình (xem mục 2)
├── bao_cao/                      ← báo cáo (.docx, .pdf) và slide (.pptx, .pdf)
│   └── nguon/                    ← code tạo báo cáo, hình và số liệu
└── src/                          ← code thử nghiệm giai đoạn đầu (không cần cho demo)
```

---

## 2. Cần tải những gì để chạy demo

> **Cách nhanh nhất:** repo GitHub đã có sẵn toàn bộ dữ liệu cần cho demo. Các file `.parquet` và `.npz` được lưu bằng **Git LFS**, nên cần cài [Git LFS](https://git-lfs.com) trước khi clone:
> ```bash
> git lfs install
> git clone https://github.com/anhvu2704/DSS.git
> cd DSS/demo/web_dss && python server.py      # Windows: nhấp đúp chay_web.bat
> ```
> Các file `chay_web.bat` và `chay_demo.bat` tự tìm thư mục `data_music/` trong repo, nên không cần đặt `DATA_DIR`. Nếu chạy bằng lệnh `python` trực tiếp, đặt `DATA_DIR` trỏ tới `DSS/data_music` (xem mục 3.3).
>
> Nếu clone mà không có Git LFS, các file `.parquet` chỉ là con trỏ vài trăm byte. Khi đó cài Git LFS rồi chạy `git lfs pull` trong thư mục repo.

Phần dưới đây liệt kê từng file, dùng khi tải thủ công (ví dụ từ Google Drive).

Demo **không cần train lại**. Chỉ cần mã nguồn demo và các file dữ liệu, kết quả mô hình đã có sẵn (tổng khoảng **230 MB**).

### 2.1. Mã nguồn

| Đường dẫn | Ghi chú |
|---|---|
| `demo/app_dss.py` | Bắt buộc, cả web mới lẫn web Gradio đều dùng file này |
| `demo/requirements.txt` | Danh sách thư viện |
| `demo/web_dss/` (cả thư mục) | Web DSS: `server.py`, `chay_web.bat`, `static/` |
| `demo/chay_demo.bat` | Không bắt buộc, chỉ để chạy giao diện Gradio |

### 2.2. Dữ liệu và kết quả mô hình (trong `data_music/`)

Giữ **đúng cấu trúc thư mục** như bảng dưới:

| File / thư mục | Dung lượng | Dùng cho |
|---|---|---|
| `data_music/artists.json` | ~0,1 MB | Danh sách kênh (lọc nghệ sĩ thật cho trang hợp tác) |
| `data_music/processed/events_clean.parquet` | ~161 MB | Bảng sự kiện đã làm sạch (lịch sử nghe, ngữ cảnh) |
| `data_music/processed/items.parquet` | ~1,4 MB | Danh mục bài hát |
| `data_music/processed/lightgcn/config.json` | nhỏ | Cấu hình LightGCN (tháng, half-life) |
| `data_music/processed/lightgcn/emb/*.npz` | ~32 MB | Vector LightGCN của từng tháng 01–10/2026 |
| `data_music/processed/lightgcn/summary_report_months.csv` | nhỏ | Kết quả LightGCN (trang Đánh giá) |
| `data_music/processed/three_tier/trong_so.json` | nhỏ | Trọng số AHP chuyên gia và trọng số hiệu chỉnh |
| `data_music/processed/three_tier/summary_report_months.csv`, `chenh_lech_ghep_cap.csv` | nhỏ | Kết quả hệ ba tầng |
| `data_music/processed/three_tier_ltr/ltr_ngu_canh_ca_nhan.txt` | ~0,2 MB | **Mô hình xếp hạng LightGBM** (chiến lược 🧠) |
| `data_music/processed/three_tier_ltr/*.csv`, `ltr_meta.json` | nhỏ | Kết quả, hệ số ngữ cảnh, mức quan trọng đặc trưng |
| `data_music/processed/editorial/*.csv` | nhỏ | Kế hoạch dịp lễ và kiểm chứng năm sau |
| `data_music/processed/lineup/so_sanh_lineup.csv` | nhỏ | Chỉ web Gradio dùng (bảng line-up) |

**Không cần tải:**
- dữ liệu thô `raw_*.parquet`, `videos.json`, `snapshots.jsonl`;
- các file `report_*.parquet` và `train_*.parquet` trong `three_tier/`, `three_tier_ltr/`;
- `lightgcn.zip`, `three_tier*.zip`;
- thư mục `src/`.

Các file này chỉ dùng khi chạy lại notebook. Nếu thiếu `three_tier_ltr/ltr_ngu_canh_ca_nhan.txt`, web vẫn chạy, nhưng chiến lược "🧠 Ngữ cảnh cá nhân (AI)" sẽ ghi "chưa có".

---

## 3. Cài đặt và chạy demo

### 3.1. Yêu cầu
- Windows, macOS hoặc Linux, có **Python 3.10 trở lên**.
- RAM khoảng 4 GB trống. Lần đầu nạp dữ liệu mất 15–60 giây.
- Có Internet để hiển thị ảnh bìa YouTube và biểu đồ (Chart.js lấy từ CDN). Phần tính toán chạy hoàn toàn trên máy.

### 3.2. Cài thư viện
```bash
pip install -r demo/requirements.txt
```

### 3.3. Chỉ đường đến thư mục dữ liệu
Mặc định code đọc dữ liệu ở `G:\My Drive\BIGDATA\data_music` (Google Drive for Desktop). Nếu bạn để dữ liệu ở chỗ khác, đặt biến môi trường `DATA_DIR` trỏ tới thư mục `data_music`:

- **Windows:** mở `demo/web_dss/chay_web.bat`, bỏ chữ `REM` ở dòng `set DATA_DIR=...` và sửa đường dẫn.
- **Hoặc trong terminal:**
  ```bash
  # Windows (PowerShell)
  $env:DATA_DIR = "D:\BIGDATA\data_music"
  # macOS / Linux
  export DATA_DIR=/home/ban/BIGDATA/data_music
  ```

### 3.4. Chạy web DSS (khuyên dùng khi demo)
```bash
cd demo/web_dss
python server.py
```
Trên Windows có thể nhấp đúp `demo/web_dss/chay_web.bat`; file này tự cài thư viện nếu máy còn thiếu. Khi cửa sổ in ra `🌐 mở http://127.0.0.1:8000`, trình duyệt sẽ tự mở. Nếu không tự mở, truy cập **http://127.0.0.1:8000**.

### 3.5. Chạy giao diện Gradio (tuỳ chọn)
```bash
cd demo
python app_dss.py        # → http://127.0.0.1:7860
```
Muốn có **link công khai** để gửi người khác: mở `colab/07_giao_dien_demo.ipynb` trên Google Colab rồi chọn *Run all*. Colab sẽ in ra link dạng `https://xxxx.gradio.live`.

### 3.6. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `FileNotFoundError ... events_clean.parquet` | Sai đường dẫn dữ liệu: kiểm tra `DATA_DIR` (mục 3.3) và cấu trúc thư mục ở mục 2.2 |
| `No module named ...` | `pip install -r demo/requirements.txt` |
| Cổng 8000 hoặc 7860 đang bận | Đặt biến `PORT`, ví dụ `$env:PORT=8010`, rồi chạy lại |
| Chiến lược 🧠 ghi "chưa có" | Thiếu `three_tier_ltr/ltr_ngu_canh_ca_nhan.txt`, hoặc chưa cài `lightgbm` |
| Không thấy ảnh bìa | Máy chưa có Internet; chức năng vẫn chạy bình thường |
| Sửa code xong nhưng web chưa đổi | Tắt cửa sổ server, chạy lại, rồi tải lại trang bằng **Ctrl + F5** |

---

## 4. Hướng dẫn demo trên web

| Trang | Làm gì |
|---|---|
| 👤 **Người dùng demo** | Nhập tên và chọn thể loại → tìm bài (gõ có dấu hay không dấu đều được) → bấm **▶ Xem**. Bài được thêm vào lịch sử và gợi ý cập nhật ngay. Đổi ngày giờ để thấy ngữ cảnh thay đổi. |
| 🎧 **Gợi ý cho người nghe** | Chọn người dùng thật và thời điểm. Bài có dấu ✅ là bài người đó thật sự nghe trong 7 ngày sau. Có nút "So sánh chiến lược". |
| 📅 **Lịch biên tập dịp lễ** | Chọn dịp (nên dùng **Tết** hoặc **Giáng sinh**) để xem mức tăng, đường cong quanh ngày lễ và danh sách bài nên đẩy. |
| 🤝 **Gợi ý hợp tác** | Chọn nghệ sĩ A (ví dụ J97) để xem đối tác mang lại nhiều fan mới nhất. |
| 📊 **Kết quả đánh giá** | Bảng và biểu đồ kết quả, dùng khi hội đồng hỏi số liệu. |
| 💡 **Cách hệ thống hoạt động** | Giải thích cơ chế, what-if, người dùng mới, cách đánh giá. |

Kịch bản demo khoảng 8 phút: **Người dùng demo** (chọn Ballad, tìm "hieuthuhai", xem 2–3 bài) → **Lịch biên tập** (Tết) → **Gợi ý hợp tác** (J97) → **Kết quả đánh giá** (khi được hỏi).

---

## 5. Chạy lại toàn bộ quy trình (không bắt buộc cho demo)

Xem chi tiết trong `colab/HUONG_DAN_CHAY.md`. Thứ tự chạy:

| # | Notebook | Môi trường | Thời gian ước tính | Kết quả ghi vào `data_music/processed/` |
|---|---|---|---|---|
| 1 | `01_eda_tien_xu_ly` | Colab CPU | 5–25 phút | `events_clean.parquet`, `items.parquet`, `spam_report.csv` |
| 2 | `02_chia_du_lieu` | Colab CPU | 10–20 phút | `splits/split_comparison.csv` |
| 3 | `03_lightgcn_cuon_chieu_kaggle` | Kaggle GPU T4 | ~9 giờ (chế độ đầy đủ) | `lightgcn/` |
| 4 | `04_ba_tang_ngu_canh_ahp_kaggle` | Kaggle GPU T4 | 20–30 phút | `three_tier/` |
| 5 | `04b_mo_hinh_ngu_canh_ca_nhan_kaggle` | Kaggle GPU T4 | 30–45 phút | `three_tier_ltr/` |
| 6 | `05_lich_bien_tap_dip_le` | Colab CPU | 5–10 phút | `editorial/` |
| 7 | `06_lineup_nghe_si` | Colab CPU | 5–15 phút | `lineup/` |

Notebook bản Kaggle cần thêm dữ liệu đầu vào qua **Add Input**: dataset chứa `events_clean.parquet` và `items.parquet`, cùng *Notebook Output* của các bước trước. Chạy bằng *Save & Run All (Commit)*, rồi tải file `.zip` ở tab Output và giải nén vào `data_music/processed/`.

Thu thập lại dữ liệu từ đầu: điền khoá API vào `api_keys.txt` (mỗi dòng một khoá), rồi chạy `python -u run_music_crawl.py`. Hạn ngạch YouTube API có giới hạn mỗi ngày; chạy lại hằng ngày thì crawl tiếp từ chỗ dừng.

---

## 6. Các file code nên đọc để hiểu dự án

Đọc theo thứ tự dưới đây là đi từ dữ liệu đến mô hình rồi đến giao diện.

| Thứ tự | File | Nội dung chính, nên xem phần nào |
|---|---|---|
| 1 | `DSS_plan.md` | Ý tưởng 3 phân hệ DSS và lý do chọn |
| 2 | `crawl_music.py`, `yt_api.py` | Quy trình crawl: chọn kênh → video → bình luận → playlist; xoay vòng khoá API, chạy tiếp được |
| 3 | `colab/01_eda_tien_xu_ly.ipynb` | Dữ liệu mẫu, EDA, **8 luật lọc spam**, hàm `add_context` (buổi, cuối tuần, mùa, dịp lễ) |
| 4 | `colab/02_chia_du_lieu.ipynb` | So sánh 7 cách chia, đo rò rỉ thông tin → chọn **đánh giá cuốn chiếu** |
| 5 | `colab/03_lightgcn_cuon_chieu.ipynb` | LightGCN bằng PyTorch: trọng số cạnh động, huấn luyện BPR, chỉnh half-life và epoch, đánh giá theo tháng |
| 6 | `colab/04_ba_tang_ngu_canh_ahp.ipynb` | Hệ ba tầng: hàm `ahp()`, `context_lift()` (mức hợp ngữ cảnh), `criteria()` (6 tiêu chí), hiệu chỉnh trọng số, chọn λ, kiểm định ghép cặp |
| 7 | `colab/04b_mo_hinh_ngu_canh_ca_nhan.ipynb` | Mô hình xếp hạng: phân tích ngữ cảnh cá nhân, `user_stats()`, `cand_batch()` (ứng viên + đặc trưng), `assemble()` (31 đặc trưng), huấn luyện LightGBM LambdaRank, SHAP |
| 8 | `colab/05_lich_bien_tap_dip_le.ipynb` | Lift thể loại × ngữ cảnh, mức tăng của bài quanh dịp lễ, kiểm chứng năm sau |
| 9 | `colab/06_lineup_nghe_si.ipynb` | Tập fan, trùng fan (Jaccard, lift), lọc kênh tổng hợp/AI, kiểm chứng hợp tác (AUC) |
| 10 | `demo/app_dss.py` | **Bộ máy chạy demo:** `recommend()` (mọi chiến lược), `ltr_rank()` và `ltr_explain()` (mô hình xếp hạng + lý do từ SHAP), `context_lift()`, `user_hist()`, `lineup()` và `partners()` |
| 11 | `demo/web_dss/server.py` | Các API: `/api/recommend`, `/api/demo/recommend` (người dùng demo, thời gian thực), `/api/search`, `/api/editorial`, `/api/collab`, `/api/eval` |
| 12 | `demo/web_dss/static/app.js` | Giao diện: từng trang, gọi API, vẽ biểu đồ |

Ghi chú:
- Đặc trưng của mô hình xếp hạng (hàm `assemble()`) là **cùng một đoạn code** trong notebook 04b và trong `demo/app_dss.py`. Nhờ vậy web tính đặc trưng giống hệt lúc huấn luyện (đã kiểm tra: sai khác bằng 0).
- `demo/app_dss.py` được sinh tự động từ `colab/07_giao_dien_demo.ipynb`. Nếu sửa, nên sửa cả hai cho đồng bộ.
- Thư mục `src/` là code thử nghiệm ở giai đoạn đầu, không dùng trong quy trình hiện tại.

---

## 7. Tài liệu kèm theo
- `bao_cao/BaoCao_DSS_AmNhac_v3.docx` (và bản `.pdf`): báo cáo đầy đủ, gồm dữ liệu, EDA, tiền xử lý, mô hình, quá trình huấn luyện và kết quả.
- `bao_cao/SlideThuyetTrinh_DSS_AmNhac.pptx`: slide thuyết trình, có ghi chú cho người trình bày.
- `colab/HUONG_DAN_CHAY.md`: hướng dẫn chi tiết chạy các notebook.

## 8. Lưu ý bảo mật và dữ liệu
- **Không chia sẻ `api_keys.txt`.** Khi nén dự án để gửi đi hoặc đưa lên GitHub, hãy loại file này ra (thêm vào `.gitignore`).
- `user_id` là mã kênh YouTube công khai của người bình luận. Khi trình bày, chỉ hiển thị dạng rút gọn và không công bố nội dung bình luận gắn với từng người.
- Dữ liệu chỉ dùng cho mục đích học tập, theo điều khoản sử dụng của YouTube Data API.

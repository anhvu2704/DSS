# Kế hoạch DSS âm nhạc Việt từ dữ liệu comment YouTube

Cập nhật: 18/11/2026

Hệ hỗ trợ ra quyết định (DSS) gồm 3 phân hệ dùng chung một bộ dữ liệu:

| Phân hệ | Câu hỏi quyết định | Người dùng |
|---|---|---|
| **A. Gợi ý bài hát 3 tầng** | Gợi ý bài gì cho user này, lúc này? | Nền tảng nghe nhạc, user cuối |
| **B. Lịch biên tập theo mùa và dịp lễ** (#7) | Đẩy bài hoặc thể loại nào, vào dịp nào, khung giờ nào? | Biên tập viên playlist, marketing |
| **C. Line-up và hợp tác nghệ sĩ** (#3) | Chọn nghệ sĩ nào cho sự kiện, feat với ai để phủ nhiều fan nhất? | Nhà tổ chức show, hãng đĩa, quản lý nghệ sĩ |

---

## 0. Dữ liệu

### Nguồn (`data_music/`, crawl bằng YouTube Data API v3)
| Nguồn | Quy mô | Trường chính |
|---|---|---|
| Video (`videos.json`) | 48.559 video, trong đó 21,4 nghìn eligible (nhạc Việt 1–10 phút) | `video_id, channel_id, title, genre, versions, duration_s, published_at, views, likes` |
| Nghệ sĩ (`artists.json`) | 133 nghệ sĩ được chọn, cân bằng 12 thể loại | `channel_id, title, genre, genre_dist, subscribers, selected` |
| Comment (`comments/*.json`) | 3,83 triệu comment gốc (01/11/2024 → 18/11/2026), 920 nghìn tác giả | `author_channel_id, video_id, text, like_count, published_at` |
| Playlist (`playlists/*.json`) | 25.302 user đã quét, 14.527 playlist, 367 nghìn bài | `user_id, playlist_id, title, video_id, added_at` |
| Snapshot (`snapshots.jsonl`) | 15.630 video, chụp 1 lần (18/11/2026) | `views, likes, comments` |

### Đã xử lý (`data_music/processed/`)
Notebook: `music_eda_preprocess.ipynb`, `music_splits.ipynb`.

- **Lọc spam:** 8 luật, giữ lại 97,6% comment.
  - Loại: chủ kênh hoặc nghệ sĩ tự comment, comment có link, số điện thoại hoặc quảng cáo, copy-paste, bot rải comment (≥10 video khác nhau trong 10 phút), tài khoản comment trên quá 150 video.
  - Giữ: fan comment dồn dập trên một MV, gộp thành một cạnh.
- **`events_clean.parquet`:** 3,78 triệu sự kiện (comment và thêm vào playlist).
  - Giờ đã đổi sang giờ Việt Nam.
  - Có sẵn ngữ cảnh: `hour, daypart, dow, weekend, month, season, holiday`.
- **`items.parquet`:** đặc trưng bài hát gồm nghệ sĩ, thể loại, dạng phát hành, thời lượng, ngày đăng.
- **`splits/`:** 7 cách chia train/val/test cho phân hệ A (xem mục A.4).

### Giới hạn chung (cần ghi trong báo cáo)
- **Comment không phải lượt nghe.** Kết luận là về **người tương tác**, không phải toàn bộ người nghe.
- **Không có nhân khẩu học** (tuổi, giới, vị trí).
- **Mẫu dữ liệu hẹp:** 133 nghệ sĩ, cửa sổ 2 năm.
- **Rò rỉ dữ liệu:** `views`/`likes` đo lúc crawl (11/2026), **không** được dùng làm đặc trưng cho các mốc trong quá khứ.

---

## A. Gợi ý bài hát 3 tầng

### A.1 Kiến trúc
```
                 ┌── User mới (0 bài) ───→ Hot theo thể loại/ngữ cảnh + bài mới + hỏi gu ban đầu
User ─ phân ──── ├── User ít (1–4 bài) ──→ Nghệ sĩ quen + ItemKNN / gộp embedding bài của LightGCN
        nhóm     └── User đủ (≥5 bài) ───→ LightGCN (trọng số cạnh động) + nghệ sĩ quen
                                   │
                                   ▼  khoảng 100 bài ứng viên
                 ┌──────── Re-rank đa tiêu chí (AHP / TOPSIS) ────────┐
                 │ liên quan (CF) · nghệ sĩ quen · độ mới · độ hot    │
                 │ · hợp ngữ cảnh (buổi/mùa/lễ) · đa dạng             │
                 └────────────────────────────────────────────────────┘
                                   ▼
                        Top-20 + lý do gợi ý
```

| Tầng | Vai trò | Kỹ thuật |
|---|---|---|
| **1. Tạo ứng viên (CF)** | Tìm khoảng 100 bài user có thể thích | LightGCN trên đồ thị user–bài |
| **2. Trọng số động** | CF bám gu *hiện tại* của user | Trọng số cạnh = f(độ gần đây, `n_comment`, `in_playlist`, `bulk_only`) |
| **3. Ngữ cảnh và quyết định** | Điều chỉnh theo lúc truy cập và mục tiêu của người vận hành | Lift thể loại × ngữ cảnh + AHP; trọng số chỉnh được (what-if) |

### A.2 Vì sao thiết kế như vậy (số liệu từ EDA)
- **CF chỉ phủ được một phần nhỏ user:** đa số user chỉ có 1–2 comment; khoảng 64 nghìn trên 909 nghìn user có ≥5 bài. Vì vậy phải chia nhóm user.
- **Cold-start là chính:** khoảng 80% người comment mỗi tháng là người mới. Nhóm user mới cần nhánh riêng: hot, ngữ cảnh, hỏi gu ban đầu.
- **User trung thành với nghệ sĩ:** comment đi theo fandom. "Nghệ sĩ quen" vừa là baseline mạnh vừa là một tiêu chí khi re-rank.
- **Comment dồn quanh lúc MV mới ra:** cần tiêu chí *độ mới* và *độ hot*.
- **Ngữ cảnh** chỉ là đại diện qua thời điểm comment. Dùng làm tầng điều chỉnh nhẹ, có hệ số α chọn trên tập val.

### A.3 Chi tiết từng thành phần
- **LightGCN:**
  - BPR loss, 3 lớp, embedding 64.
  - Che bài user đã tương tác và bài ra mắt sau mốc.
- **Trọng số cạnh động:**
  - Công thức: `w = exp(-Δt/τ) · (1 + log(1+n_comment)) · (β nếu in_playlist) · (γ<1 nếu bulk_only)`.
  - Đưa vào bước lan truyền (chuẩn hóa có trọng số) hoặc làm trọng số mẫu cho BPR.
  - Mọi số liệu cạnh chỉ tính trên sự kiện **trước mốc**. File trong `splits/` đã làm sẵn.
- **User ít lịch sử:** embedding user = trung bình embedding các bài đã tương tác (fold-in, không cần train lại), cộng điểm nghệ sĩ quen.
- **User mới:** bài hot 30 ngày theo thể loại, nhân với lift ngữ cảnh hiện tại; thêm bước chọn 3 nghệ sĩ hoặc thể loại khi mới vào.
- **Re-rank AHP:**
  - Ma trận so sánh cặp cho 6 tiêu chí, kiểm tra CR < 0,1.
  - Có các bộ trọng số mẫu: "khám phá", "trung thành", "theo mùa".
- **Giải thích:** "vì bạn hay nghe <nghệ sĩ>", "đang hot tuần này", "hợp buổi tối", "nhạc Tết".

### A.4 Đánh giá
- **Phép chia** (đã tạo 7 cách trong `splits/`, chọn sau khi xem `split_comparison.csv`):
  - **Chính:** `C_cuon_chieu`, mốc chung mỗi tháng. T1–4/2026 để chỉnh tham số, T5–10/2026 để báo cáo. Khoảng 29 nghìn lượt user test, không rò rỉ.
  - **Phụ:** `A_thang10`, test tháng 10/2026, gần thực tế nhất.
  - **Tham chiếu:** `R_ngau_nhien`, để cho thấy chia ngẫu nhiên làm điểm "đẹp giả" bao nhiêu.
- **Chỉ số:**
  - Recall@20, NDCG@20, HitRate@20.
  - **Recall trên nghệ sĩ mới** (giá trị khám phá).
  - Độ mới (tuổi trung vị của bài gợi ý), độ đa dạng (số nghệ sĩ trong top-20).
  - Khoảng tin cậy 95% bằng bootstrap theo user.
- **Ablation:**

| Phiên bản | Mục đích |
|---|---|
| Phổ biến đến mốc / Hot 30 ngày / Nghệ sĩ quen + phổ biến | Baseline |
| LightGCN | CF thuần |
| + trọng số động | Thời gian có giúp không? |
| + re-rank ngữ cảnh (α) | Ngữ cảnh có giúp không? |
| + AHP đầy đủ | Đánh đổi giữa độ chính xác, độ mới và đa dạng |
| Theo nhóm user (mới / ít / đủ) | Mỗi nhóm hưởng lợi từ thành phần nào |

- **Cold-start:** khoảng 3.000 lượt user mới có ≥3 bài trong tháng test. Lấy bài đầu tiên của họ, gợi ý các bài sau.

---

## B. Lịch biên tập theo mùa và dịp lễ (#7)

### B.1 Bài toán
> "Tuần tới là Trung thu / Tết / 20-10: nên đẩy thể loại nào, bài nào, vào khung giờ nào?"

- **Người dùng:** biên tập viên playlist, marketing của nền tảng hoặc hãng đĩa.
- **Đầu ra:** danh sách bài hoặc thể loại nên đẩy theo từng dịp và khung giờ, kèm mức tăng so với ngày thường.

### B.2 Dữ liệu dùng (đã có sẵn)
- `events_clean.parquet`: `ts, hour, daypart, dow, weekend, month, season, holiday`.
- Ghép với `items.parquet`: `genre, artist, versions`.
- **Dịp lễ đã gắn sẵn:**
  - Theo âm lịch: Tết (±7 ngày), Trung thu, Vu Lan.
  - Ngày cố định: Tết dương, Valentine, 8/3, 30/4–1/5, 2/9, 20/10, 20/11, Noel.
- **Số sự kiện quanh dịp lễ:** Tết 74,8 nghìn; Trung thu 25,5 nghìn; 20/11 15,9 nghìn; Vu Lan 13,8 nghìn.

### B.3 Mô hình
1. **Lift:** `lift(g, c) = P(thể loại g | ngữ cảnh c) / P(thể loại g)`, với c là dịp lễ, mùa, buổi hoặc thứ.
   - Tính được cho thể loại, nghệ sĩ và từng bài (bài cần đủ số sự kiện).
   - Khoảng tin cậy bằng bootstrap. Bỏ các ô có quá ít sự kiện, ví dụ dưới 30.
2. **Mức tăng của bài quanh dịp:** tương tác trong cửa sổ ±k ngày quanh dịp so với 4 tuần trước đó. Kiểm tra lặp lại qua hai năm (Tết 2025 và Tết 2026) để tránh trùng hợp.
3. **Xếp hạng đề xuất:** `điểm = lift × log(độ phổ biến) × độ ổn định qua 2 năm`. Lọc theo thể loại hoặc nghệ sĩ mà người dùng chọn.
4. *(Tùy chọn)* Từ khóa trong tên playlist ("tết", "trung thu", "buồn", "chill", "ngủ") để xác nhận nhãn ngữ cảnh.

### B.4 Giao diện DSS (what-if)
- **Đầu vào:** dịp lễ hoặc mùa, khung giờ, thể loại muốn tập trung, số bài.
- **Đầu ra:**
  - Bản đồ nhiệt lift thể loại × dịp và thể loại × giờ.
  - Top bài "nên đẩy" kèm mức tăng và khoảng tin cậy.
  - Đường tương tác theo ngày quanh dịp.
- **Liên kết với phân hệ A:** cùng bảng lift dùng làm tiêu chí "hợp ngữ cảnh" khi re-rank.

### B.5 Kiểm chứng
- **Kiểm tra trên năm sau:** tính lift từ dịp năm 2025, kiểm tra trên cùng dịp năm 2026, ví dụ Tết 2025 → Tết 2026, Trung thu 2025 → Trung thu 2026.
- **Chỉ số:** tương quan hạng (Spearman) của lift giữa hai năm; precision@k của danh sách "nên đẩy".

### B.6 Giới hạn
- Chỉ có khoảng 2 lần lặp cho mỗi dịp (2025, 2026), nên mức tin cậy về mùa vụ còn hạn chế.
- Comment quanh dịp lễ có thể do MV mới ra trùng dịp, không phải do dịp lễ. Cần tách bài mới ra (bài đăng trong vòng 14 ngày) để so riêng.

---

## C. Line-up và hợp tác nghệ sĩ (#3)

### C.1 Bài toán
- **C1. Line-up:** chọn k nghệ sĩ cho sự kiện với ngân sách B, sao cho **tổng số fan riêng biệt tiếp cận được lớn nhất**.
- **C2. Hợp tác:** nghệ sĩ X nên feat với ai để **mở rộng tệp fan nhiều nhất**, tức ít trùng fan, hoặc **chắc ăn nhất**, tức trùng fan vừa phải và cùng gu.

### C.2 Dữ liệu dùng
- Từ `events_clean.parquet` ghép với nghệ sĩ của video: tập fan `F(a)` = các user đã tương tác với nghệ sĩ a.
  - Có thể lọc fan "thật": ≥2 bài của a, hoặc tương tác trong 12 tháng gần nhất.
- `artists.json`: thể loại và subscriber. **Chi phí** được ước lượng từ subscriber, hoặc người dùng tự nhập cát-xê.

### C.3 Mô hình
1. **Ma trận trùng fan giữa từng cặp nghệ sĩ:**
   - Jaccard: `|F(a)∩F(b)| / |F(a)∪F(b)|`.
   - Lift: chuẩn hóa theo quy mô fan của hai bên.
   - Kèm khoảng tin cậy hoặc kiểm định: so với mức trùng ngẫu nhiên.
2. **Mạng nghệ sĩ:**
   - Cạnh là mức trùng fan. Phát hiện cộng đồng bằng Louvain hoặc Leiden.
   - Các cụm có thể khác thể loại gốc, ví dụ bolero gần dân ca.
3. **C1, phủ tối đa có ngân sách:**
   - `max |∪_{a∈S} F(a)|` với ràng buộc `Σ cost(a) ≤ B`, `|S| ≤ k`. Có thể thêm ràng buộc như "≥1 nghệ sĩ mỗi thể loại X" hoặc ép chọn/ép loại.
   - Giải bằng thuật toán tham lam theo tỉ lệ `fan mới thêm / chi phí`. Đảm bảo đạt khoảng (1 − 1/e) so với tối ưu.
   - Có thể so với lời giải chính xác bằng quy hoạch nguyên (ILP, PuLP) khi tập nhỏ.
4. **C2, xếp hạng đối tác cho X:**
   - `mở rộng(b) = |F(b) \ F(X)|`: số fan mới.
   - `phù hợp(b)`: độ tương đồng gu, tính bằng cosine embedding nghệ sĩ (trung bình embedding bài từ LightGCN của phân hệ A) hoặc cosine phân bố thể loại.
   - Kết hợp hai tiêu chí bằng AHP. Người dùng chọn ưu tiên "mở rộng" hay "an toàn".

### C.4 Giao diện DSS (what-if)
- **Đầu vào:** ngân sách, k, thể loại bắt buộc, nghệ sĩ ép chọn hoặc ép loại, định nghĩa "fan thật".
- **Đầu ra:**
  - Line-up đề xuất.
  - Đường độ phủ tăng dần khi thêm từng nghệ sĩ.
  - Biểu đồ Venn hoặc UpSet cho mức trùng.
  - Đồ thị mạng nghệ sĩ: kích thước node là số fan, màu là thể loại, độ dày cạnh là mức trùng.
- **Liên kết với phân hệ A:** embedding bài và nghệ sĩ từ LightGCN dùng cho "độ phù hợp gu".

### C.5 Kiểm chứng
- **Theo thời gian:** tính mức trùng trên dữ liệu đến 30/04/2026. Kiểm tra xem các cặp nghệ sĩ có feat hoặc collab thật sau đó (tìm "ft."/"feat"/"x" trong tiêu đề video) có mức trùng cao hơn ngẫu nhiên không.
- **So sánh line-up:** tham lam so với chọn theo subscriber cao nhất, với cùng ngân sách. So độ phủ fan.

### C.6 Giới hạn
- Fan ở đây là người comment, thiên về fan nhiệt tình.
- Chỉ có 133 nghệ sĩ.
- Chi phí chỉ là ước lượng.

---

## Lộ trình

| Bước | Việc | Phân hệ | Trạng thái |
|---|---|---|---|
| 1 | Crawl comment, playlist, snapshot | Chung | ✅ (đủ, không cần crawl lại) |
| 2 | EDA và tiền xử lý (`colab/01_eda_tien_xu_ly`) | Chung | ✅ code; ⬜ chạy trên Colab |
| 3 | 7 cách chia và baseline (`colab/02_chia_du_lieu`) | A | ✅ code; ⬜ chạy |
| 4–5 | LightGCN và trọng số cạnh động, cuốn chiếu (`colab/03_lightgcn_cuon_chieu`) | A | ✅ code; ⬜ chạy |
| 6 | Lift ngữ cảnh, lịch biên tập, kiểm tra năm sau (`colab/05_lich_bien_tap_dip_le`) | B | ✅ code; ⬜ chạy |
| 7 | 3 tầng: phân nhánh user, re-rank AHP và ngữ cảnh, giải thích, what-if (`colab/04_ba_tang_ngu_canh_ahp`) | A | ✅ code; ⬜ chạy |
| 8 | Trùng fan, mạng nghệ sĩ, line-up (tham lam/ILP), đối tác AHP (`colab/06_lineup_nghe_si`) | C | ✅ code; ⬜ chạy |
| 9 | Bảng điều khiển what-if: hiện bằng ipywidgets trong 04/05/06; Streamlit nếu cần | Chung | ✅ widget; ⬜ Streamlit |
| 10 | Báo cáo: ablation, khoảng tin cậy, giới hạn | Chung | ⬜ |

Hướng dẫn chạy: `colab/HUONG_DAN_CHAY.md`.

**Ghi chú vận hành:**
- Chạy `python crawl_music.py snapshot` hằng ngày (khoảng 300 unit) để có chuỗi view và like theo thời gian. Chuỗi này dùng cho tiêu chí "độ hot" và mở rộng sau này.
- Quota API reset vào khoảng 14–15h (giờ Việt Nam).

// Báo cáo môn học — Times New Roman, chữ đen, A4, lề 3-2-2-2 cm, đánh số trang, mục lục tự động
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell, WidthType, BorderStyle,
  ShadingType, ImageRun, PageBreak, Footer, PageNumber, TableOfContents, LevelFormat, SectionType, VerticalAlign,
} = require("docx");

const FIG = path.join(__dirname, "fig");
const FONT = "Times New Roman";
const BLACK = "000000";
const SZ = 26; // 13 pt

// ───────── tiện ích ─────────
const run = (t, o = {}) => new TextRun({ text: t, font: FONT, color: BLACK, size: o.size || SZ, bold: o.bold, italics: o.italics, break: o.break });
function rich(text, o = {}) { // **đậm** và *nghiêng* trong chuỗi
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(run(text.slice(last, m.index), o));
    const s = m[0];
    if (s.startsWith("**")) out.push(run(s.slice(2, -2), { ...o, bold: true }));
    else out.push(run(s.slice(1, -1), { ...o, italics: true }));
    last = m.index + s.length;
  }
  if (last < text.length) out.push(run(text.slice(last), o));
  return out;
}
const P = (t, o = {}) => new Paragraph({
  children: rich(t, o), alignment: o.align || AlignmentType.JUSTIFIED,
  indent: o.noIndent ? undefined : { firstLine: 567 }, spacing: { line: 360, before: 0, after: 120 }, keepNext: o.keepNext,
});
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run(t, { bold: true, size: 28 })], pageBreakBefore: true });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [run(t, { bold: true })] });
const H3 = t => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [run(t, { bold: true, italics: true })] });
const B = (t, lvl = 0) => new Paragraph({ children: rich(t), numbering: { reference: "dot", level: lvl }, alignment: AlignmentType.JUSTIFIED, spacing: { line: 360, after: 60 } });
const N = (t, ref = "num1") => new Paragraph({ children: rich(t), numbering: { reference: ref, level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { line: 360, after: 60 } });
const CAP = t => new Paragraph({ children: [run(t, { italics: true, size: 24 })], alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 } });
const TCAP = t => new Paragraph({ children: [run(t, { bold: true, size: 24 })], alignment: AlignmentType.CENTER, spacing: { before: 160, after: 80 }, keepNext: true });
const BR = () => new Paragraph({ children: [new PageBreak()] });
const EMPTY = (n = 1) => Array.from({ length: n }, () => new Paragraph({ children: [run("")] }));

function pngSize(f) { const b = fs.readFileSync(f); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; }
function FIGURE(file, caption, widthCm = 15.5) {
  const f = path.join(FIG, file); const { w, h } = pngSize(f);
  const wp = Math.round(widthCm / 2.54 * 96);
  return [new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 0 },
    children: [new ImageRun({ type: "png", data: fs.readFileSync(f), transformation: { width: wp, height: Math.round(wp * h / w) },
      altText: { title: caption, description: caption, name: file } })] }), CAP(caption)];
}

const TW = 9071; // khổ A4 trừ lề 3 + 2 cm (DXA)
const border = { style: BorderStyle.SINGLE, size: 4, color: BLACK };
const borders = { top: border, bottom: border, left: border, right: border };
function TABLE(rows, widths, o = {}) {
  const sum = widths.reduce((a, b) => a + b, 0);
  const cw = widths.map(w => Math.round(w / sum * TW));
  cw[cw.length - 1] += TW - cw.reduce((a, b) => a + b, 0);
  return new Table({
    width: { size: TW, type: WidthType.DXA }, columnWidths: cw,
    rows: rows.map((r, i) => new TableRow({
      tableHeader: i === 0, cantSplit: true,
      children: r.map((c, j) => new TableCell({
        borders, width: { size: cw[j], type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER,
        shading: i === 0 ? { fill: "E7E6E6", type: ShadingType.CLEAR, color: "auto" } : undefined,
        margins: { top: 40, bottom: 40, left: 90, right: 90 },
        children: [new Paragraph({ spacing: { line: 276, before: 0, after: 0 },
          alignment: (j > 0 && o.numAlign && i > 0) ? AlignmentType.CENTER : (i === 0 ? AlignmentType.CENTER : AlignmentType.LEFT),
          children: rich(String(c), { size: 22, bold: i === 0 || (o.boldRows || []).includes(i) }) })],
      })),
    })),
  });
}

// ───────── nội dung ─────────
const cover = [
  new Paragraph({ alignment: AlignmentType.CENTER, children: [run("BỘ GIÁO DỤC VÀ ĐÀO TẠO", { bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [run("TRƯỜNG ĐẠI HỌC [TÊN TRƯỜNG]", { bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [run("KHOA [TÊN KHOA]", { bold: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: BLACK, space: 1 } }, children: [run("")] }),
  ...EMPTY(5),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 }, children: [run("BÁO CÁO MÔN HỌC", { bold: true, size: 32 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 400 }, children: [run("[TÊN MÔN HỌC]", { bold: true, size: 28 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 }, children: [run("ĐỀ TÀI:", { bold: true, size: 28 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 }, children: [run("HỆ HỖ TRỢ RA QUYẾT ĐỊNH CHO NỀN TẢNG ÂM NHẠC VIỆT", { bold: true, size: 32 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [run("TỪ DỮ LIỆU BÌNH LUẬN VÀ PLAYLIST YOUTUBE", { bold: true, size: 32 })] }),
  ...EMPTY(5),
  ...[["Giảng viên hướng dẫn", "[Họ và tên giảng viên]"], ["Sinh viên thực hiện", "[Họ và tên – MSSV]"], ["Lớp", "[Mã lớp]"]].map(([a, b]) =>
    new Paragraph({ indent: { left: 2268 }, spacing: { after: 80 }, children: [run(a + ": ", { bold: true }), run(b)] })),
  ...EMPTY(6),
  new Paragraph({ alignment: AlignmentType.CENTER, children: [run("[Thành phố], tháng 11 năm 2026", { italics: true })] }),
];

const front = [
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: [run("MỤC LỤC", { bold: true, size: 28 })] }),
  new TableOfContents("Mục lục", { hyperlink: true, headingStyleRange: "1-3" }),
  BR(),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: [run("DANH MỤC TỪ VIẾT TẮT", { bold: true, size: 28 })] }),
  TABLE([["Viết tắt", "Ý nghĩa"],
    ["AHP", "Analytic Hierarchy Process – Quy trình phân tích thứ bậc"],
    ["BPR", "Bayesian Personalized Ranking – hàm mất mát xếp hạng theo cặp"],
    ["CF", "Collaborative Filtering – lọc cộng tác"],
    ["CR", "Consistency Ratio – tỉ số nhất quán của AHP"],
    ["DSS", "Decision Support System – hệ hỗ trợ ra quyết định"],
    ["EDA", "Exploratory Data Analysis – phân tích khám phá dữ liệu"],
    ["KTC", "Khoảng tin cậy"],
    ["LightGCN", "Light Graph Convolution Network – mạng tích chập đồ thị rút gọn cho gợi ý"],
    ["LTR", "Learning to Rank – học xếp hạng"],
    ["NDCG", "Normalized Discounted Cumulative Gain"],
    ["SHAP", "SHapley Additive exPlanations – phân rã đóng góp đặc trưng"]], [1.2, 5]),
];

const ch1 = [
  H1("CHƯƠNG 1. GIỚI THIỆU ĐỀ TÀI"),
  H2("1.1. Bối cảnh và lý do chọn đề tài"),
  P("Thị trường nhạc số Việt Nam phát triển mạnh, trong đó YouTube là kênh phát hành chính của phần lớn nghệ sĩ. Mỗi ngày có hàng trăm video âm nhạc mới, khiến người nghe khó tìm được nội dung phù hợp, còn đơn vị phát hành và người biên tập nội dung khó quyết định nên đẩy bài nào, vào lúc nào, hợp tác với ai."),
  P("Dữ liệu bình luận (comment) và danh sách phát (playlist) công khai trên YouTube là nguồn **tín hiệu quan tâm chủ động** của người nghe: ai bình luận bài nào, vào thời điểm nào. Đề tài khai thác nguồn dữ liệu này để xây dựng một **hệ hỗ trợ ra quyết định (DSS)** phục vụ ba nhóm quyết định: gợi ý bài hát cho người nghe, lập lịch biên tập theo dịp lễ, và gợi ý nghệ sĩ hợp tác."),
  H2("1.2. Mục tiêu"),
  B("Thu thập và làm sạch dữ liệu bình luận, playlist của 133 kênh âm nhạc Việt (11/2024–10/2026)."),
  B("Xây dựng hệ gợi ý bài hát có tính đến **thời điểm và ngữ cảnh** (buổi, cuối tuần, mùa, dịp lễ), xử lý được người nghe mới và bài hát mới."),
  B("Đánh giá khách quan bằng phương pháp **cuốn chiếu theo thời gian**, so sánh với các phương án cơ sở, có kiểm định thống kê."),
  B("Xây dựng giao diện web DSS cho phép người vận hành thử phương án (what-if) và mô phỏng người dùng theo thời gian thực."),
  H2("1.3. Phạm vi và câu hỏi nghiên cứu"),
  P("Phạm vi: các video âm nhạc của 133 kênh được chọn, dữ liệu công khai. “Nghe” được hiểu là **bình luận hoặc thêm vào playlist** (YouTube không công khai lượt nghe theo từng người). Các câu hỏi chính:"),
  N("Mô hình đồ thị (LightGCN) có học được gu người nghe tốt hơn các luật đơn giản không, và trọng số theo thời gian có giúp không?", "num1"),
  N("Kết hợp nhiều tiêu chí (gu, nghệ sĩ quen, độ mới, độ hot, ngữ cảnh) bằng AHP so với học máy xếp hạng, phương án nào tốt hơn?", "num1"),
  N("Ngữ cảnh – đặc biệt là ngữ cảnh **riêng của từng người** – đóng góp bao nhiêu vào chất lượng gợi ý?", "num1"),
  H2("1.4. Đóng góp chính"),
  B("Bộ dữ liệu sạch 3,78 triệu sự kiện, 909 nghìn người nghe, 15.630 bài hát; quy trình lọc spam 8 luật giữ lại khoảng 97–98% bình luận thật."),
  B("Mô hình LightGCN với trọng số cạnh động: Recall@20 đạt 43,0%, cao hơn LightGCN thường 5,2 điểm % (có ý nghĩa thống kê)."),
  B("Mô hình xếp hạng LightGBM LambdaRank với 31 đặc trưng: HitRate@20 đạt **56,0%**, cao hơn phương án tốt nhất trước đó 6,6 điểm %."),
  B("Phân tích định lượng vai trò của ngữ cảnh và giao diện web DSS gồm gợi ý theo thời gian thực, lịch biên tập dịp lễ, gợi ý hợp tác."),
  H2("1.5. Bố cục báo cáo"),
  P("Chương 2 trình bày cơ sở lý thuyết. Chương 3 mô tả dữ liệu và tiền xử lý. Chương 4 trình bày các mô hình và kiến trúc hệ thống. Chương 5 trình bày thực nghiệm và kết quả. Chương 6 kết luận, nêu hạn chế và hướng phát triển."),
];

const ch2 = [
  H1("CHƯƠNG 2. CƠ SỞ LÝ THUYẾT"),
  H2("2.1. Hệ hỗ trợ ra quyết định"),
  P("Hệ hỗ trợ ra quyết định (DSS) là hệ thống thông tin hỗ trợ con người ra quyết định trong các bài toán bán cấu trúc, gồm ba thành phần: **dữ liệu**, **mô hình** và **giao diện tương tác**. Khác với hệ tự động hoàn toàn, DSS đưa ra phương án kèm lý do và cho phép người dùng thay đổi giả định (phân tích what-if) để so sánh các phương án."),
  H2("2.2. Hệ gợi ý và lọc cộng tác"),
  P("Lọc cộng tác (CF) dựa trên giả định người có hành vi giống nhau trong quá khứ sẽ thích những thứ giống nhau. Với dữ liệu phản hồi ngầm (bình luận, playlist), bài toán thường được đặt dưới dạng **xếp hạng**: với mỗi người, xếp các bài đã tương tác lên trên các bài chưa tương tác."),
  P("**LightGCN** biểu diễn người và bài là các nút trên đồ thị hai phía, lan truyền vector qua các cạnh tương tác trong L lớp (không dùng phép biến đổi phi tuyến), vector cuối là trung bình các lớp. Mô hình được huấn luyện bằng hàm mất mát **BPR**: với mỗi cặp (người u, bài đã tương tác i, bài ngẫu nhiên j), cực đại xác suất điểm của i lớn hơn j."),
  H2("2.3. Vấn đề khởi đầu lạnh (cold-start)"),
  P("Người dùng mới chưa có lịch sử và bài hát mới chưa có tương tác khiến CF không áp dụng được. Các hướng xử lý phổ biến: dùng độ phổ biến và độ mới; dùng thông tin nội dung (nghệ sĩ, thể loại, tiêu đề); **fold-in** – suy ra vector người dùng từ trung bình vector các bài họ vừa tương tác mà không cần huấn luyện lại."),
  H2("2.4. Quy trình phân tích thứ bậc (AHP)"),
  P("AHP chuyển phán đoán so sánh từng cặp tiêu chí của chuyên gia (thang Saaty 1–9) thành trọng số bằng vector riêng chính của ma trận so sánh. Tính nhất quán được kiểm tra bằng tỉ số CR = CI/RI; CR < 0,1 được xem là chấp nhận được."),
  H2("2.5. Học xếp hạng với LightGBM LambdaRank"),
  P("Học xếp hạng (Learning to Rank) huấn luyện mô hình trực tiếp cho mục tiêu xếp hạng. **LambdaRank** tối ưu gián tiếp NDCG bằng cách nhân gradient theo cặp với mức thay đổi NDCG khi đổi chỗ hai mục. **LightGBM** là thư viện cây tăng cường gradient, hỗ trợ biến phân loại gốc (tách theo nhóm giá trị) và học các tương tác phi tuyến giữa đặc trưng."),
  P("**SHAP** phân rã điểm dự đoán của mô hình thành tổng đóng góp của từng đặc trưng, dùng để giải thích lý do gợi ý và đo “hệ số hiệu dụng” của từng nhóm đặc trưng."),
  H2("2.6. Phương pháp đánh giá"),
  B("**Đánh giá cuốn chiếu theo thời gian (rolling-origin):** với mỗi tháng kiểm tra, mô hình chỉ dùng dữ liệu trước tháng đó, tránh rò rỉ thông tin tương lai."),
  B("**HitRate@K / Recall@K:** tỉ lệ bài thật nằm trong K bài gợi ý. **NDCG@K:** có tính vị trí, bài đúng càng gần đầu càng được điểm cao."),
  B("**Khoảng tin cậy bootstrap theo người dùng** và **chênh lệch ghép cặp** giữa hai hệ trên cùng truy vấn: nếu khoảng tin cậy 95% không chứa 0 thì khác biệt có ý nghĩa thống kê."),
];

const ch3 = [
  H1("CHƯƠNG 3. DỮ LIỆU VÀ TIỀN XỬ LÝ"),
  H2("3.1. Thu thập dữ liệu"),
  P("Dữ liệu được thu thập qua YouTube Data API cho 133 kênh âm nhạc Việt: thông tin kênh, danh sách video, toàn bộ bình luận và các playlist công khai chứa video của các kênh. Đã thu thập đủ 14.559/14.560 video có bình luận (video còn thiếu chỉ có 3 bình luận). Bảng 3.1 tóm tắt quy mô dữ liệu sau làm sạch."),
  TCAP("Bảng 3.1. Quy mô dữ liệu sau tiền xử lý"),
  TABLE([["Thành phần", "Số lượng"], ["Sự kiện (bình luận + thêm playlist)", "3.780.267"], ["Người nghe", "909.449"],
    ["Cặp (người nghe, bài hát) khác nhau", "1.776.894"], ["Bài hát (video) trong danh mục", "15.630"], ["Kênh âm nhạc", "133"],
    ["Khoảng thời gian", "11/2024 – 10/2026"]], [3, 1.4], { numAlign: true }),
  H2("3.2. Phân tích khám phá"),
  P("Dữ liệu rất **thưa**: phần lớn người nghe chỉ có 1–2 tương tác; chỉ khoảng 18 nghìn người có từ 10 bài trở lên. Hành vi mang tính **fandom** rõ rệt: người nghe quay lại khi nghệ sĩ quen ra bài mới. Khoảng **72%** lượt quan tâm mới trong các tháng kiểm tra là bài vừa phát hành trong tháng. Nhiều nghệ sĩ có rất ít fan chung: chỉ khoảng 4,7% fan theo dõi từ hai nghệ sĩ trở lên."),
  H2("3.3. Lọc bình luận spam"),
  P("Bình luận được lọc bằng 8 luật: (1) thiếu tác giả; (2) ngoài khoảng thời gian; (3) video ngoài danh mục; (4) chủ kênh hoặc nghệ sĩ tự bình luận; (5) chứa đường link, số điện thoại hoặc từ khoá quảng cáo; (6) sao chép – cùng một nội dung dài lặp lại trên nhiều video hoặc nhiều kênh; (7) bình luận dồn dập trên ≥ 10 video khác nhau trong 10 phút; (8) tài khoản tương tác với hơn 150 video. Luật (7) ban đầu loại nhầm 17% bình luận do fan bình luận dồn dập trên cùng một MV; sau khi sửa để đếm **số video khác nhau**, quy trình giữ lại khoảng 97–98% bình luận."),
  H2("3.4. Đặc trưng ngữ cảnh thời gian"),
  P("Mỗi sự kiện được gắn ngữ cảnh theo giờ Việt Nam: **buổi** (sáng, trưa, chiều, tối, khuya), **ngày thường/cuối tuần**, **mùa** và **dịp lễ** (Tết Nguyên đán ±7 ngày; Trung thu, Vu Lan ±1 ngày theo âm lịch; các ngày lễ dương lịch như 30/4–1/5, 2/9, 20/10, 20/11, Giáng sinh, Valentine…)."),
  H2("3.5. Lựa chọn cách chia dữ liệu"),
  P("Bảy cách chia được so sánh (chia ngẫu nhiên, để lại bài cuối, chia theo người, chia theo tháng…). Chia ngẫu nhiên cho kết quả cao giả tạo do rò rỉ thông tin tương lai. Đề tài chọn **cuốn chiếu theo tháng**: các tháng 01–04/2026 dùng để chỉnh tham số, các tháng **05–10/2026** dùng để báo cáo kết quả; đồ thị huấn luyện giữ bài có ≥ 5 người và người có ≥ 2 bài."),
];

const ch4 = [
  H1("CHƯƠNG 4. MÔ HÌNH VÀ KIẾN TRÚC HỆ THỐNG"),
  H2("4.1. Kiến trúc tổng thể"),
  P("Hình 4.1 mô tả kiến trúc hệ thống. Dữ liệu sau tiền xử lý được dùng cho ba phân hệ: (A) gợi ý bài hát – lõi của hệ thống; (B) lịch biên tập theo dịp lễ; (C) gợi ý hợp tác nghệ sĩ. Toàn bộ được đưa lên một giao diện web DSS."),
  ...FIGURE("h5_kientruc.png", "Hình 4.1. Kiến trúc tổng thể của hệ thống"),
  H2("4.2. LightGCN với trọng số cạnh động"),
  P("Mỗi cạnh (người u, bài i) có trọng số phản ánh mức độ và độ gần đây của tương tác: w = max(0,5^(Δt/h), 0,05) × (1 + ln(1 + số bình luận)) × hệ số playlist, trong đó Δt là số ngày từ lần tương tác cuối và h là **chu kỳ bán rã** (half-life). Ma trận kề được chuẩn hoá đối xứng theo trọng số; khi huấn luyện BPR, cạnh dương được lấy mẫu theo xác suất tỉ lệ với w. Tham số: vector 64 chiều, 3 lớp, tốc độ học 10⁻³, batch 4.096. Half-life được chọn trong {không, 60, 180} ngày trên các tháng chỉnh tham số."),
  H2("4.3. Hệ gợi ý ba tầng kết hợp AHP"),
  H3("4.3.1. Ba tầng xử lý"),
  B("**Tầng 1 – phân nhánh người nghe:** *mới* (0 bài), *ít* (1–4 bài), *đủ* (≥ 5 bài)."),
  B("**Tầng 2 – ứng viên:** mọi bài đã phát hành trước thời điểm gợi ý, trừ bài người đó đã nghe."),
  B("**Tầng 3 – xếp hạng:** chấm điểm theo 6 tiêu chí rồi giới hạn tối đa 3 bài mỗi nghệ sĩ để tăng đa dạng."),
  H3("4.3.2. Sáu tiêu chí"),
  TCAP("Bảng 4.1. Các tiêu chí chấm điểm của hệ ba tầng"),
  TABLE([["Tiêu chí", "Cách tính"],
    ["Liên quan (CF)", "Tích vô hướng vector người – bài của LightGCN; người ngoài đồ thị dùng fold-in"],
    ["Nghệ sĩ quen", "Số bài của nghệ sĩ người đó đã nghe (chuẩn hoá log)"],
    ["Bài mới của nghệ sĩ quen", "Đã từng nghe nghệ sĩ × độ mới của bài"],
    ["Độ mới", "exp(−tuổi bài / 60 ngày), tính tại thời điểm truy vấn"],
    ["Độ hot", "Số lượt trong 30 ngày ngay trước ngày truy vấn"],
    ["Hợp ngữ cảnh", "Tổng log mức tăng của bài theo buổi, cuối tuần, mùa, dịp lễ (làm mượt chung → nghệ sĩ → bài; bài mới mượn từ khoá dịp lễ trong tiêu đề)"]], [1.4, 4]),
  H3("4.3.3. Trọng số"),
  P("Hai nguồn trọng số được so sánh: (i) **AHP chuyên gia** – ma trận so sánh cặp cho từng nhánh, đều đạt CR < 0,1; (ii) **hiệu chỉnh từ dữ liệu** – thử 157 bộ trọng số (bộ chuyên gia, 6 bộ mẫu và 150 bộ ngẫu nhiên) trên tháng 01–04/2026, mỗi nhánh giữ bộ có HitRate cao nhất, rồi chọn thêm hệ số λ cho độ mạnh ngữ cảnh."),
  H2("4.4. Mô hình xếp hạng học ngữ cảnh cá nhân (LightGBM LambdaRank)"),
  P("Phân tích 18 nghìn người nghe có từ 10 bài trở lên cho thấy ngữ cảnh mang tính cá nhân (Bảng 4.2). Từ đó, đề tài xây dựng mô hình xếp hạng hai tầng: tầng ứng viên lấy hợp của top-60 bài theo ba cách chấm (hiệu chỉnh, chuyên gia, nghệ sĩ quen → bài mới), được khoảng 100–180 bài mỗi truy vấn; tầng xếp hạng dùng LightGBM LambdaRank với 31 đặc trưng."),
  TCAP("Bảng 4.2. Phân tích tính cá nhân của ngữ cảnh"),
  TABLE([["Câu hỏi", "Kết quả", "Hệ quả thiết kế"],
    ["Mỗi người có giờ nghe riêng?", "Lệch khỏi mức chung gấp 2,3 lần ngẫu nhiên; buổi chủ đạo lặp lại 40% (ngẫu nhiên 22%)", "Thói quen giờ giấc cá nhân có thật"],
    ["Cùng một người, buổi khác nghe nghệ sĩ khác?", "Thông tin tương hỗ dư +19–24% so với hoán vị", "Thêm đặc trưng nghệ sĩ × buổi cá nhân"],
    ["Sở thích bài mới ổn định?", "Tương quan nửa đầu – nửa sau 0,59", "Thêm đặc trưng “sở thích bài mới”"],
    ["Dịp lễ mang tính cá nhân?", "Tương quan 0,11", "Dịp lễ giữ ở mức bài (chung)"]], [2, 2.6, 2]),
  P("Đặc trưng gồm ba nhóm: **nền** (CF, nghệ sĩ quen, độ mới, độ hot, tuổi bài, độ phổ biến, gu thể loại, sở thích bài mới…); **ngữ cảnh chung** (mức hợp ngữ cảnh của bài theo từng chiều, từ khoá dịp lễ, ngữ cảnh thô của truy vấn dưới dạng biến phân loại); **ngữ cảnh cá nhân** (người này nghe thể loại/nghệ sĩ của bài vào buổi, ngày hiện tại nhiều hơn mức thường của chính họ bao nhiêu, có làm mượt). Mô hình học trên tháng 01–03, chọn số cây trên tháng 04. LightGCN (CF) và mô hình xếp hạng được huấn luyện **tách hai tầng**: điểm CF là một đặc trưng đầu vào."),
  H2("4.5. Lịch biên tập theo dịp lễ"),
  P("Với mỗi dịp lễ, hệ thống (i) nhận diện nhóm bài có **từ khoá của dịp** trong tiêu đề (ví dụ “Tết”, “Xuân”, “Vu Lan”) và đo mức tăng lượt nghe trong dịp so với kỳ vọng; (ii) xếp hạng các bài đã có lịch sử theo mức tăng trong dịp; (iii) vẽ đường cong lượt nghe ±14 ngày quanh ngày lễ qua các năm; (iv) gợi ý thể loại phù hợp từng khung giờ."),
  H2("4.6. Gợi ý hợp tác nghệ sĩ"),
  P("Fan của một nghệ sĩ là người đã tương tác với ít nhất hai bài khác nhau của nghệ sĩ đó trong 12 tháng gần nhất. Kênh tổng hợp/show (29 kênh) và kênh nhạc AI (18 kênh) được loại, còn 86 nghệ sĩ. Với nghệ sĩ A, các đối tác B được xếp theo **số fan mới mang lại** (fan của B chưa là fan của A), tổng fan hoặc lượt tương tác, kèm số fan chung và mức hợp gu (độ tương đồng vector LightGCN)."),
  H2("4.7. Giao diện web DSS"),
  P("Hệ thống web gồm máy chủ FastAPI dùng lại toàn bộ mã tính toán và giao diện HTML/JavaScript tự xây dựng, với các trang: gợi ý cho người nghe (chọn thời điểm, ngữ cảnh, chiến lược; đánh dấu bài người đó thật sự nghe trong 7 ngày sau); **người dùng demo** (chọn thể loại, tìm và xem bài, gợi ý cập nhật theo thời gian thực, dưới 0,1 giây mỗi lần); lịch biên tập; gợi ý hợp tác; kết quả đánh giá và trang giải thích cơ chế. Đặc trưng tính trên web được kiểm tra khớp tuyệt đối với lúc huấn luyện."),
];

const ch5 = [
  H1("CHƯƠNG 5. THỰC NGHIỆM VÀ KẾT QUẢ"),
  H2("5.1. Thiết lập thực nghiệm"),
  P("Huấn luyện trên Kaggle (GPU Tesla T4). LightGCN được huấn luyện lại cho từng tháng chỉ với dữ liệu trước tháng đó. Kết quả báo cáo trên 6 tháng 05–10/2026: notebook 03 đánh giá theo người – tháng (29.259 lượt), notebook 04/04b đánh giá theo truy vấn (549.618 lượt: 270.276 của người mới, 169.340 của người ít lịch sử, 110.002 của người đủ lịch sử)."),
  H2("5.2. Kết quả LightGCN"),
  P("Trên các tháng chỉnh tham số, half-life 60 ngày ở epoch 30 cho Recall@20 trung bình cao nhất (0,355), so với 0,322 của LightGCN thường (epoch 60). Kết quả trên tháng báo cáo được trình bày ở Bảng 5.1 và Hình 5.1."),
  TCAP("Bảng 5.1. Kết quả LightGCN trên tháng 05–10/2026"),
  TABLE([["Mô hình", "Recall@20", "NDCG@20", "Recall nghệ sĩ mới"],
    ["Phổ biến", "0,029", "0,010", "0,023"], ["Hot 30 ngày", "0,277", "0,125", "0,174"], ["Nghệ sĩ quen + phổ biến", "0,318", "0,144", "0,000"],
    ["LightGCN", "0,379", "0,194", "0,066"], ["**LightGCN + trọng số động**", "**0,430**", "**0,251**", "0,092"]], [2.6, 1.2, 1.2, 1.5], { numAlign: true }),
  ...FIGURE("h1_lightgcn.png", "Hình 5.1. Recall@20 của các mô hình (notebook 03)", 14),
  P("LightGCN động cao hơn LightGCN thường **+5,15 điểm %** (KTC 95% [+4,80; +5,51]) và cao hơn luật “nghệ sĩ quen” +11,3 điểm %; thắng ở cả 10/10 tháng. Đáng chú ý, luật “nghệ sĩ quen” gần như không gợi ý được nghệ sĩ mới, trong khi LightGCN động đạt 9,2%."),
  H2("5.3. Kết quả hệ ba tầng và mô hình xếp hạng"),
  P("Bảng 5.2 so sánh các hệ trên cùng 549.618 truy vấn. Trọng số hiệu chỉnh chọn λ = 0 ở cả ba nhánh, nên phiên bản “hiệu chỉnh + ngữ cảnh” trùng với “hiệu chỉnh”."),
  TCAP("Bảng 5.2. HitRate@20 trên tháng 05–10/2026"),
  TABLE([["Hệ thống", "Tất cả", "Mới", "Ít", "Đủ", "Bài mới ra", "Bài cũ"],
    ["Hot 30 ngày", "19,3%", "23,0%", "16,9%", "14,0%", "17,7%", "23,5%"],
    ["LightGCN động", "14,1%", "23,0%", "5,1%", "5,9%", "10,2%", "24,0%"],
    ["Nghệ sĩ quen → bài mới", "45,3%", "32,0%", "53,4%", "**65,5%**", "60,4%", "7,0%"],
    ["3 tầng · AHP chuyên gia", "40,6%", "29,7%", "47,6%", "56,5%", "46,3%", "**26,1%**"],
    ["3 tầng · hiệu chỉnh", "49,4%", "42,1%", "55,5%", "58,2%", "66,4%", "6,5%"],
    ["**Mô hình xếp hạng (04b)**", "**56,0%**", "**49,1%**", "**61,4%**", "64,5%", "**71,0%**", "18,1%"]], [2.6, 1, 1, 1, 1, 1.1, 1], { numAlign: true }),
  ...FIGURE("h2_hitrate_nhanh.png", "Hình 5.2. HitRate@20 theo nhánh người nghe và theo loại bài"),
  TCAP("Bảng 5.3. Chênh lệch ghép cặp của mô hình xếp hạng (04b), KTC 95%"),
  TABLE([["So với", "Tất cả", "Nhánh mới", "Nhánh ít", "Nhánh đủ"],
    ["3 tầng · hiệu chỉnh", "+6,55 [+6,44; +6,67]", "+7,06", "+5,89", "+6,31"],
    ["3 tầng · AHP chuyên gia", "+15,41 [+15,23; +15,58]", "+19,44", "+13,74", "+8,07"],
    ["Nghệ sĩ quen → bài mới", "+10,70 [+10,56; +10,86]", "+17,11", "+8,00", "−0,91"]], [2.2, 2, 1.1, 1.1, 1.1], { numAlign: true }),
  P("Mô hình xếp hạng là hệ tốt nhất: **HitRate@20 = 56,0%** (KTC 95% [55,8%; 56,2%]), cao hơn hệ hiệu chỉnh +6,6 điểm % và thắng ở cả ba nhánh; chỉ thua luật “nghệ sĩ quen” 0,9 điểm % ở nhánh người nghe lâu năm. Mô hình cải thiện đồng thời bài mới ra (71,0% so với 66,4%) và bài cũ (18,1% so với 6,5%) – điều mà cộng điểm tuyến tính không làm được. AHP chuyên gia vẫn khai thác bài cũ tốt nhất (26,1%) nhờ trọng số độ mới thấp và dựa nhiều vào gu, nghệ sĩ quen. Kết quả cho thấy rõ **đánh đổi** giữa độ chính xác tổng thể và khai thác kho nhạc – một quyết định của người vận hành."),
  H2("5.4. Vai trò của ngữ cảnh"),
  P("Với hệ ba tầng, sau khi độ mới và độ hot được tính đúng theo thời điểm truy vấn, hệ số ngữ cảnh tối ưu λ* = 0, tức ngữ cảnh không cải thiện thêm HitRate. Với mô hình xếp hạng, phần đóng góp được đo bằng SHAP (Hình 5.3): nhóm nền chiếm 89,5%; ngữ cảnh chung khoảng 10% (ngày trong tuần 5,3%, mùa 2,3%, dịp lễ 2,0%, buổi 0,6%); ngữ cảnh cá nhân chỉ khoảng 0,3%."),
  ...FIGURE("h3_shap_ngucanh.png", "Hình 5.3. Hệ số hiệu dụng của từng nhóm đặc trưng ngữ cảnh (SHAP)", 14),
  P("Kết luận: ngữ cảnh cá nhân **tồn tại** (Bảng 4.2) nhưng yếu so với độ mới, độ hot và nghệ sĩ quen nên mô hình gần như không dùng. Lưu ý mức đóng góp được đo bằng SHAP, chưa phải thí nghiệm loại bỏ đặc trưng rồi huấn luyện lại."),
  H2("5.5. Lịch biên tập theo dịp lễ"),
  P("Ngữ cảnh thể hiện giá trị rõ ở **cấp nội dung**. Nhóm bài có từ khoá của dịp được nghe trong dịp nhiều hơn hẳn ngày thường (Hình 5.4): Valentine ×15,9; Vu Lan ×9,9; Trung thu ×4,6; 30/4–1/5 ×3,2; Tết ×3,1 (920 bài); Quốc khánh ×2,8; Giáng sinh ×2,6. Đường cong lượt nghe của các bài Tết đã có từ trước cho thấy đỉnh ×2,5 (2025) và ×6,1 (2026) quanh Tết; bài Giáng sinh đạt ×11,8 ở cả hai năm – lặp lại qua các năm, phù hợp để lên lịch đẩy nội dung trước dịp."),
  ...FIGURE("h4_tukhoa_dipe.png", "Hình 5.4. Mức tăng lượt nghe trong dịp của nhóm bài có từ khoá dịp lễ", 14),
  H2("5.6. Gợi ý hợp tác nghệ sĩ"),
  P("Sau khi loại kênh tổng hợp và kênh AI, mức trùng fan tính trước 05/2026 dự báo được các cặp hợp tác thật xuất hiện sau đó với **AUC 0,68** (p < 0,001), trong khi trước khi lọc chỉ đạt AUC 0,54 (không có ý nghĩa). Ví dụ: với nghệ sĩ J97 (13.197 fan), gợi ý số một là MCK, mang lại thêm 7.952 fan mới (+60%), tiếp theo là Quang Hùng MasterD (+4.844) và HIEUTHUHAI (+3.454)."),
  H2("5.7. Hệ thống demo"),
  P("Giao diện web cho phép tạo người dùng mới, chọn thể loại yêu thích; mỗi bài được xem sẽ được ghi vào lịch sử phiên và danh sách gợi ý cập nhật ngay (fold-in, nghệ sĩ quen, nhánh người nghe, ngữ cảnh cá nhân). Thử nghiệm: người dùng chọn Bolero, sau khi xem 3 bài rap, số bài rap trong top-20 tăng từ 0 lên 14. Thời gian mỗi lần gợi ý dưới 0,1 giây."),
];

const ch6 = [
  H1("CHƯƠNG 6. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN"),
  H2("6.1. Kết luận"),
  B("Đã xây dựng quy trình dữ liệu hoàn chỉnh từ thu thập, lọc spam đến gắn ngữ cảnh cho 3,78 triệu sự kiện."),
  B("LightGCN với trọng số cạnh động cải thiện +5,2 điểm % Recall@20 so với LightGCN thường; thời gian là yếu tố ngữ cảnh mạnh nhất."),
  B("Mô hình xếp hạng LightGBM đạt HitRate@20 56,0%, tốt nhất trong các hệ đã thử, nhờ học tương tác phi tuyến giữa độ mới, độ hot, gu và nghệ sĩ quen."),
  B("Ngữ cảnh cá nhân tồn tại trong dữ liệu nhưng đóng góp không đáng kể vào xếp hạng; giá trị của ngữ cảnh nằm ở lập lịch biên tập theo dịp lễ."),
  B("Hệ thống DSS hoàn chỉnh với phân tích what-if, mô phỏng người dùng thời gian thực, lịch biên tập và gợi ý hợp tác."),
  H2("6.2. Hạn chế"),
  B("“Nghe” được thay bằng bình luận/playlist; 72% lượt quan tâm là bài vừa đăng nên chỉ số đánh giá thiên về độ mới."),
  B("“Nghệ sĩ” là kênh YouTube, một số kênh là hãng đĩa hoặc chương trình tổng hợp."),
  B("Tầng ứng viên chỉ chứa 59–84% bài thật, giới hạn trần của mô hình xếp hạng; mô hình dừng sớm ở 31 cây."),
  B("Đóng góp ngữ cảnh đo bằng SHAP, chưa có thí nghiệm loại bỏ đầy đủ; các tháng báo cáo không chứa Tết, Valentine."),
  B("Phần ưu tiên thể loại cho người dùng demo là quy tắc bổ sung, không phải do mô hình học."),
  H2("6.3. Hướng phát triển"),
  B("Tạo vector cho bài mới từ trung bình vector các bài cùng nghệ sĩ; dùng mô hình ngôn ngữ tiếng Việt cho tiêu đề."),
  B("Mở rộng tầng ứng viên, tinh chỉnh tham số LightGBM, chạy thí nghiệm loại bỏ từng tiêu chí ngữ cảnh."),
  B("Dành suất khám phá (bandit) cho bài và nghệ sĩ mới; kết hợp dữ liệu lượt nghe thật nếu có."),
];

const refs = [
  H1("TÀI LIỆU THAM KHẢO"),
  ...[
    "[1] X. He, K. Deng, X. Wang, Y. Li, Y. Zhang, M. Wang, “LightGCN: Simplifying and Powering Graph Convolution Network for Recommendation,” in Proc. SIGIR, 2020.",
    "[2] S. Rendle, C. Freudenthaler, Z. Gantner, L. Schmidt-Thieme, “BPR: Bayesian Personalized Ranking from Implicit Feedback,” in Proc. UAI, 2009.",
    "[3] T. L. Saaty, The Analytic Hierarchy Process. New York: McGraw-Hill, 1980.",
    "[4] C. J. C. Burges, “From RankNet to LambdaRank to LambdaMART: An Overview,” Microsoft Research Technical Report MSR-TR-2010-82, 2010.",
    "[5] G. Ke et al., “LightGBM: A Highly Efficient Gradient Boosting Decision Tree,” in Proc. NeurIPS, 2017.",
    "[6] S. M. Lundberg, S.-I. Lee, “A Unified Approach to Interpreting Model Predictions,” in Proc. NeurIPS, 2017.",
    "[7] R. J. Hyndman, G. Athanasopoulos, Forecasting: Principles and Practice, 3rd ed. OTexts, 2021 (đánh giá cuốn chiếu theo thời gian).",
    "[8] G. Adomavicius, A. Tuzhilin, “Context-Aware Recommender Systems,” in Recommender Systems Handbook. Springer, 2011.",
    "[9] E. Turban, R. Sharda, D. Delen, Decision Support and Business Intelligence Systems, 9th ed. Pearson, 2011.",
    "[10] Google, “YouTube Data API v3 – Reference,” developers.google.com/youtube/v3.",
  ].map(t => P(t, { noIndent: true, align: AlignmentType.LEFT })),
  H1("PHỤ LỤC. CẤU TRÚC MÃ NGUỒN VÀ CÁCH CHẠY"),
  TCAP("Bảng P.1. Các notebook và thành phần hệ thống"),
  TABLE([["Thành phần", "Nội dung", "Môi trường"],
    ["01_eda_tien_xu_ly", "Mẫu dữ liệu, EDA, lọc spam, gắn ngữ cảnh", "Colab (CPU)"],
    ["02_chia_du_lieu", "So sánh 7 cách chia dữ liệu", "Colab (CPU)"],
    ["03_lightgcn_cuon_chieu", "LightGCN + trọng số động, đánh giá cuốn chiếu", "Kaggle (GPU T4)"],
    ["04_ba_tang_ngu_canh_ahp", "Hệ ba tầng, AHP, hiệu chỉnh trọng số, ngữ cảnh", "Kaggle (GPU T4)"],
    ["04b_mo_hinh_ngu_canh_ca_nhan", "LightGBM LambdaRank, ngữ cảnh cá nhân, SHAP", "Kaggle (GPU T4)"],
    ["05_lich_bien_tap_dip_le", "Mức tăng theo dịp lễ, kiểm chứng năm sau", "Colab (CPU)"],
    ["06_lineup_nghe_si", "Trùng fan, mạng nghệ sĩ, gợi ý hợp tác", "Colab (CPU)"],
    ["demo/web_dss", "Web DSS: FastAPI + HTML/JS (chạy chay_web.bat)", "Máy cá nhân"]], [2.4, 3.2, 1.4]),
];

// ───────── tài liệu ─────────
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 24, color: BLACK })] })] });
const page = { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1701, right: 1134, header: 567, footer: 567 } };

const doc = new Document({
  creator: "Nhóm thực hiện", title: "Hệ hỗ trợ ra quyết định cho nền tảng âm nhạc Việt", features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: SZ, color: BLACK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 28, bold: true, color: BLACK }, paragraph: { alignment: AlignmentType.CENTER, spacing: { before: 0, after: 360 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: SZ, bold: true, color: BLACK }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: SZ, bold: true, italics: true, color: BLACK }, paragraph: { spacing: { before: 160, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "dot", levels: [{ level: 0, format: LevelFormat.BULLET, text: "–", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 720, hanging: 360 } }, run: { font: FONT, color: BLACK } } }] },
    { reference: "num1", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1)", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 720, hanging: 360 } }, run: { font: FONT, color: BLACK } } }] },
  ] },
  sections: [
    { properties: { page }, children: cover },
    { properties: { page, type: SectionType.NEXT_PAGE, pageNumbers: { start: 1 } }, footers: { default: footer },
      children: [...front, ...ch1, ...ch2, ...ch3, ...ch4, ...ch5, ...ch6, ...refs] },
  ],
});

const out = process.argv[2] || path.join(__dirname, "BaoCao_DSS_AmNhac.docx");
Packer.toBuffer(doc).then(buf => { fs.writeFileSync(out, buf); console.log("ok", out, buf.length); });

// Báo cáo môn học (bản đầy đủ) — Times New Roman, chữ đen, A4, lề 3-2-2-2 cm, đánh số trang, mục lục tự động
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, Table, TableRow, TableCell, WidthType, BorderStyle,
  ShadingType, ImageRun, PageBreak, Footer, PageNumber, TableOfContents, LevelFormat, SectionType, VerticalAlign,
} = require("docx");

const FIG = path.join(__dirname, "fig");
const S = JSON.parse(fs.readFileSync(path.join(__dirname, "stats.json"), "utf8"));
const S2 = JSON.parse(fs.readFileSync(path.join(__dirname, "stats2.json"), "utf8"));
const FONT = "Times New Roman", BLACK = "000000", SZ = 26;
const vn = (x, d = 0) => Number(x).toLocaleString("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d });
const pc = (x, d = 1) => vn(100 * x, d) + "%";

// ───────── tiện ích định dạng ─────────
const run = (t, o = {}) => new TextRun({ text: t, font: FONT, color: BLACK, size: o.size || SZ, bold: o.bold, italics: o.italics, superScript: o.sup, subScript: o.sub });
function rich(text, o = {}) {
  const out = []; const re = /(\*\*[^*]+\*\*|\*[^*]+\*)/g; let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(run(text.slice(last, m.index), o));
    const s = m[0];
    out.push(s.startsWith("**") ? run(s.slice(2, -2), { ...o, bold: true }) : run(s.slice(1, -1), { ...o, italics: true }));
    last = m.index + s.length;
  }
  if (last < text.length) out.push(run(text.slice(last), o));
  return out;
}
const P = (t, o = {}) => new Paragraph({ children: rich(t, o), alignment: o.align || AlignmentType.JUSTIFIED,
  indent: o.noIndent ? undefined : { firstLine: 567 }, spacing: { line: 360, before: 0, after: 120 }, keepNext: o.keepNext });
const EQ = t => new Paragraph({ children: [run(t, { italics: true })], alignment: AlignmentType.CENTER, spacing: { line: 360, before: 60, after: 120 } });
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run(t, { bold: true, size: 28 })], pageBreakBefore: true });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [run(t, { bold: true })] });
const H3 = t => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [run(t, { bold: true, italics: true })] });
const B = t => new Paragraph({ children: rich(t), numbering: { reference: "dot", level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { line: 360, after: 60 } });
let numRef = 0;
const NL = items => { numRef++; const ref = "n" + numRef; NUMS.push(ref); return items.map(t => new Paragraph({ children: rich(t), numbering: { reference: ref, level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { line: 360, after: 60 } })); };
const NUMS = [];
const CAP = t => new Paragraph({ children: [run(t, { italics: true, size: 24 })], alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 } });
const TCAP = t => new Paragraph({ children: [run(t, { bold: true, size: 24 })], alignment: AlignmentType.CENTER, spacing: { before: 160, after: 80 }, keepNext: true });
const SRC = t => new Paragraph({ children: [run(t, { italics: true, size: 22 })], alignment: AlignmentType.LEFT, spacing: { before: 40, after: 160 } });
const BR = () => new Paragraph({ children: [new PageBreak()] });
const EMPTY = (n = 1) => Array.from({ length: n }, () => new Paragraph({ children: [run("")] }));

function pngSize(f) { const b = fs.readFileSync(f); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; }
let figNo = {};
function FIGURE(file, caption, widthCm = 15.5) {
  const f = path.join(FIG, file); const { w, h } = pngSize(f); const wp = Math.round(widthCm / 2.54 * 96);
  return [new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 0 },
    children: [new ImageRun({ type: "png", data: fs.readFileSync(f), transformation: { width: wp, height: Math.round(wp * h / w) },
      altText: { title: caption, description: caption, name: file } })] }), CAP(caption)];
}
const TW = 9071;
const bd = { style: BorderStyle.SINGLE, size: 4, color: BLACK };
const borders = { top: bd, bottom: bd, left: bd, right: bd };
function TABLE(rows, widths, o = {}) {
  const sum = widths.reduce((a, b) => a + b, 0);
  const cw = widths.map(w => Math.round(w / sum * TW)); cw[cw.length - 1] += TW - cw.reduce((a, b) => a + b, 0);
  return new Table({ width: { size: TW, type: WidthType.DXA }, columnWidths: cw,
    rows: rows.map((r, i) => new TableRow({ tableHeader: i === 0, cantSplit: true,
      children: r.map((c, j) => new TableCell({ borders, width: { size: cw[j], type: WidthType.DXA }, verticalAlign: VerticalAlign.CENTER,
        shading: i === 0 ? { fill: "E7E6E6", type: ShadingType.CLEAR, color: "auto" } : undefined, margins: { top: 40, bottom: 40, left: 80, right: 80 },
        children: [new Paragraph({ spacing: { line: 264, before: 0, after: 0 },
          alignment: i === 0 ? AlignmentType.CENTER : (j > 0 && o.num ? AlignmentType.CENTER : AlignmentType.LEFT),
          children: rich(String(c), { size: o.size || 22, bold: i === 0 || (o.bold || []).includes(i) }) })] })) })) });
}

// ───────── số liệu ─────────
const sp = S.spam, ws = S.window;
const ltr = Object.fromEntries(S2.ltr_summary.map(r => [r[0], r]));
const tt = Object.fromEntries(S2.tt_summary.map(r => [r[0], r]));
const pairOf = (w, g = "tất cả") => S2.ltr_pairs.find(r => r[1].includes(w) && r[2] === g);
const lgs = S2.lg_summary;
const NAME = { "LTR · ngữ cảnh cá nhân": "Mô hình xếp hạng ngữ cảnh", "3 tầng · hiệu chỉnh": "Ba tầng – trọng số hiệu chỉnh", "3 tầng · AHP chuyên gia": "Ba tầng – AHP chuyên gia", "Nghệ sĩ quen → bài mới": "Nghệ sĩ quen → bài mới" };
const W = S2.tw; const CRIT = ["CF", "Nghệ sĩ quen", "Bài mới NS quen", "Độ mới", "Độ hot", "Ngữ cảnh"];

// ───────── TRANG BÌA, MỤC LỤC ─────────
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
  new TableOfContents("Mục lục", { hyperlink: true, headingStyleRange: "1-3" }), BR(),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 }, children: [run("DANH MỤC TỪ VIẾT TẮT VÀ THUẬT NGỮ", { bold: true, size: 28 })] }),
  TABLE([["Viết tắt / thuật ngữ", "Ý nghĩa"],
    ["AHP", "Analytic Hierarchy Process – quy trình phân tích thứ bậc, chuyển phán đoán so sánh cặp thành trọng số"],
    ["BPR", "Bayesian Personalized Ranking – hàm mất mát xếp hạng theo cặp cho phản hồi ngầm"],
    ["CF", "Collaborative Filtering – lọc cộng tác"],
    ["CR", "Consistency Ratio – tỉ số nhất quán của ma trận AHP"],
    ["DSS", "Decision Support System – hệ hỗ trợ ra quyết định"],
    ["EDA", "Exploratory Data Analysis – phân tích khám phá dữ liệu"],
    ["Fold-in", "Suy ra vector sở thích của người dùng mới từ vector các bài họ vừa tương tác, không cần huấn luyện lại"],
    ["Half-life", "Chu kỳ bán rã: số ngày để trọng số của một tương tác giảm còn một nửa"],
    ["HitRate@K / Recall@K", "Tỉ lệ bài đúng nằm trong K bài gợi ý"],
    ["KTC", "Khoảng tin cậy (95%)"],
    ["LambdaRank", "Thuật toán học xếp hạng tối ưu gián tiếp NDCG"],
    ["LightGBM", "Thư viện cây quyết định tăng cường gradient của Microsoft"],
    ["LightGCN", "Light Graph Convolution Network – mạng tích chập đồ thị rút gọn cho gợi ý"],
    ["NDCG@K", "Normalized Discounted Cumulative Gain – độ đo xếp hạng có tính vị trí"],
    ["SHAP", "SHapley Additive exPlanations – phân rã đóng góp của từng đặc trưng vào dự đoán"],
    ["Truy vấn (query)", "Một lần người nghe tương tác lần đầu với một bài, tại một thời điểm và ngữ cảnh cụ thể"]], [1.6, 5]),
];

// ───────── CHƯƠNG 1 ─────────
const ch1 = [
  H1("CHƯƠNG 1. GIỚI THIỆU ĐỀ TÀI"),
  H2("1.1. Bối cảnh"),
  P("Thị trường nhạc số Việt Nam tăng trưởng nhanh, trong đó YouTube là kênh phát hành và tiếp cận khán giả quan trọng nhất của phần lớn nghệ sĩ và hãng đĩa. Mỗi tháng có hàng trăm video âm nhạc mới được đăng tải; người nghe gặp khó khăn trong việc tìm nội dung phù hợp, còn đơn vị phát hành, người biên tập nội dung và nhà quản lý nghệ sĩ thường phải ra quyết định dựa trên cảm tính: nên giới thiệu bài nào cho ai, nên đẩy nội dung nào vào dịp lễ sắp tới, nên mời nghệ sĩ nào hợp tác."),
  P("Khác với các nền tảng nghe nhạc chuyên dụng, YouTube không công khai lịch sử nghe của từng người. Tuy nhiên, **bình luận** và **danh sách phát (playlist) công khai** là hai nguồn tín hiệu quan tâm chủ động: người nghe chỉ bình luận hoặc thêm bài vào playlist khi thực sự quan tâm. Mỗi bình luận còn mang theo **thời điểm**, cho phép phân tích hành vi theo buổi trong ngày, ngày trong tuần, mùa và dịp lễ."),
  H2("1.2. Vấn đề đặt ra"),
  P("Đề tài giải quyết bài toán xây dựng một **hệ hỗ trợ ra quyết định (DSS)** cho nền tảng âm nhạc Việt dựa trên dữ liệu bình luận và playlist YouTube. Ba nhóm quyết định được hỗ trợ:"),
  ...NL(["**Gợi ý bài hát cho người nghe:** tại một thời điểm, người nghe nên được giới thiệu những bài nào; xử lý được cả người nghe mới (chưa có lịch sử) và bài hát mới (chưa có tương tác).",
    "**Lập lịch biên tập theo dịp lễ:** dịp nào nên đẩy nội dung chủ đề gì, những bài nào, và trước bao lâu.",
    "**Gợi ý hợp tác nghệ sĩ:** một nghệ sĩ nên hợp tác (feat) với nghệ sĩ nào để tiếp cận nhiều khán giả mới nhất."]),
  H2("1.3. Mục tiêu"),
  B("Thu thập, làm sạch và mô tả bộ dữ liệu bình luận, playlist của 133 kênh âm nhạc Việt trong 24 tháng (11/2024 – 10/2026)."),
  B("Phân tích khám phá để hiểu đặc điểm hành vi: độ thưa, tính “fandom”, ảnh hưởng của thời gian và dịp lễ."),
  B("Xây dựng và so sánh các mô hình gợi ý: luật đơn giản, mô hình đồ thị LightGCN, hệ ba tầng kết hợp AHP, và mô hình học xếp hạng có ngữ cảnh cá nhân."),
  B("Đánh giá khách quan bằng phương pháp **cuốn chiếu theo thời gian**, có khoảng tin cậy và kiểm định ghép cặp."),
  B("Xây dựng giao diện web DSS cho phép phân tích what-if và mô phỏng người dùng theo thời gian thực."),
  H2("1.4. Phạm vi"),
  B("Dữ liệu: video âm nhạc công khai của 133 kênh được chọn; bình luận từ 01/11/2024 đến 31/10/2026; playlist công khai của người bình luận."),
  B("“Nghe” được hiểu là **bình luận hoặc thêm vào playlist** – không phải lượt nghe thật."),
  B("“Nghệ sĩ” được đồng nhất với **kênh YouTube** phát hành bài hát."),
  B("Ngữ cảnh chỉ gồm thông tin thời gian (buổi, ngày trong tuần, mùa, dịp lễ); không dùng vị trí, thiết bị hay thông tin cá nhân."),
  H2("1.5. Câu hỏi nghiên cứu"),
  ...NL(["Mô hình đồ thị LightGCN có học được “gu” người nghe tốt hơn các luật đơn giản không? Đưa yếu tố thời gian vào trọng số cạnh có giúp không?",
    "Kết hợp nhiều tiêu chí bằng trọng số cố định (AHP hoặc hiệu chỉnh từ dữ liệu) so với học máy xếp hạng, phương án nào tốt hơn và tốt hơn ở đâu?",
    "Ngữ cảnh – đặc biệt là ngữ cảnh **riêng của từng người** – đóng góp bao nhiêu vào chất lượng gợi ý?",
    "Ngữ cảnh dịp lễ có giá trị gì cho việc lập lịch nội dung?"]),
  H2("1.6. Phương pháp tổng quát"),
  P("Quy trình gồm sáu bước: (1) thu thập dữ liệu qua YouTube Data API; (2) làm sạch, lọc bình luận spam và gắn ngữ cảnh thời gian; (3) phân tích khám phá; (4) thiết kế cách chia dữ liệu không rò rỉ thông tin tương lai; (5) huấn luyện và chỉnh tham số các mô hình trên các tháng 01–04/2026, đánh giá trên các tháng 05–10/2026; (6) đưa các mô hình vào giao diện web DSS. Toàn bộ huấn luyện được thực hiện trên Kaggle với GPU Tesla T4."),
  H2("1.7. Đóng góp chính"),
  B(`Bộ dữ liệu sạch ${vn(S.n_events)} sự kiện của ${vn(S.n_users)} người nghe trên ${vn(S.n_items)} bài hát; quy trình lọc spam 8 luật giữ lại ${pc(S.cfg.kept_comment_share)} bình luận.`),
  B("Mô hình LightGCN với trọng số cạnh động đạt Recall@20 = 43,0%, cao hơn LightGCN thường 5,2 điểm phần trăm (có ý nghĩa thống kê)."),
  B(`Mô hình xếp hạng ngữ cảnh (LightGBM LambdaRank, 31 đặc trưng) đạt HitRate@20 = ${pc(ltr["LTR · ngữ cảnh cá nhân"][1])}, cao hơn phương án tốt nhất trước đó 6,6 điểm phần trăm.`),
  B("Phân tích định lượng vai trò của ngữ cảnh: tồn tại ngữ cảnh cá nhân nhưng đóng góp không đáng kể; giá trị của ngữ cảnh nằm ở cấp nội dung (dịp lễ)."),
  B("Hệ thống web DSS: gợi ý theo thời gian thực, lịch biên tập dịp lễ, gợi ý hợp tác nghệ sĩ."),
  H2("1.8. Bố cục báo cáo"),
  P("Chương 2 trình bày cơ sở lý thuyết. Chương 3 mô tả quá trình thu thập và cấu trúc dữ liệu. Chương 4 phân tích khám phá dữ liệu. Chương 5 trình bày tiền xử lý và thiết kế đánh giá. Chương 6 mô tả các mô hình và kiến trúc hệ thống. Chương 7 trình bày quá trình huấn luyện. Chương 8 trình bày kết quả và thảo luận. Chương 9 kết luận và nêu hướng phát triển."),
];

// ───────── CHƯƠNG 2 ─────────
const ch2 = [
  H1("CHƯƠNG 2. CƠ SỞ LÝ THUYẾT"),
  H2("2.1. Hệ hỗ trợ ra quyết định"),
  P("Hệ hỗ trợ ra quyết định là hệ thống thông tin dựa trên máy tính hỗ trợ con người ra quyết định trong các bài toán bán cấu trúc hoặc phi cấu trúc. Một DSS điển hình có ba thành phần: **quản lý dữ liệu**, **quản lý mô hình** (các mô hình phân tích, tối ưu, dự báo) và **giao diện người dùng** cho phép tương tác. Điểm khác biệt so với hệ tự động hoàn toàn là DSS đưa ra phương án kèm lý do, cho phép người dùng thay đổi giả định để so sánh các phương án (**phân tích what-if**), và để quyết định cuối cùng cho con người."),
  H2("2.2. Hệ gợi ý"),
  H3("2.2.1. Các hướng tiếp cận"),
  B("**Dựa trên nội dung (content-based):** gợi ý mục giống mục người dùng đã thích theo thuộc tính (thể loại, nghệ sĩ…)."),
  B("**Lọc cộng tác (collaborative filtering – CF):** dựa trên giả định những người có hành vi giống nhau trong quá khứ sẽ thích những thứ giống nhau."),
  B("**Lai (hybrid):** kết hợp nhiều nguồn tín hiệu; phần lớn hệ thống thực tế thuộc loại này."),
  H3("2.2.2. Phản hồi ngầm và bài toán xếp hạng"),
  P("Bình luận và playlist là **phản hồi ngầm (implicit feedback)**: chỉ có tín hiệu dương (người dùng đã tương tác), không có tín hiệu âm rõ ràng. Một bài chưa được tương tác có thể do người dùng không thích, hoặc đơn giản là chưa biết đến. Vì vậy bài toán thường được đặt dưới dạng **xếp hạng**: với mỗi người dùng, xếp các bài họ sẽ tương tác lên trên các bài còn lại."),
  H3("2.2.3. Gợi ý theo ngữ cảnh"),
  P("Hệ gợi ý theo ngữ cảnh mở rộng quan hệ người dùng – mục thành người dùng – mục – ngữ cảnh. Có ba cách đưa ngữ cảnh vào: **lọc trước** (chỉ dùng dữ liệu cùng ngữ cảnh để huấn luyện), **lọc sau** (điều chỉnh danh sách gợi ý theo ngữ cảnh) và **mô hình hoá trực tiếp** (ngữ cảnh là đầu vào của mô hình). Đề tài thử nghiệm cả lọc sau (hệ ba tầng) và mô hình hoá trực tiếp (mô hình xếp hạng)."),
  H2("2.3. Mô hình LightGCN"),
  P("LightGCN biểu diễn người dùng và bài hát là các nút trên đồ thị hai phía, cạnh là tương tác. Mỗi nút có vector nhúng ban đầu e⁽⁰⁾. Ở mỗi lớp, vector được lan truyền từ hàng xóm với chuẩn hoá đối xứng, không dùng phép biến đổi tuyến tính hay hàm kích hoạt phi tuyến:"),
  EQ("e_u^(k+1) = Σ_{i∈N(u)} e_i^(k) / √(|N(u)|·|N(i)|),     e_i^(k+1) = Σ_{u∈N(i)} e_u^(k) / √(|N(i)|·|N(u)|)"),
  P("Vector cuối cùng là trung bình các lớp e = (e⁽⁰⁾ + e⁽¹⁾ + … + e⁽ᴸ⁾)/(L+1); điểm dự đoán là tích vô hướng ŷ(u,i) = e_u · e_i. Việc lan truyền nhiều lớp cho phép mô hình nắm bắt quan hệ bậc cao: hai người cùng nghe một bài, rồi bài khác của người kia."),
  H2("2.4. Hàm mất mát BPR"),
  P("Bayesian Personalized Ranking huấn luyện mô hình sao cho với mỗi bộ ba (người u, bài đã tương tác i, bài ngẫu nhiên j), điểm của i cao hơn j:"),
  EQ("L_BPR = − Σ ln σ( ŷ(u,i) − ŷ(u,j) ) + λ‖Θ‖²"),
  P("trong đó σ là hàm sigmoid và λ là hệ số điều chuẩn L2."),
  H2("2.5. Vấn đề khởi đầu lạnh (cold-start)"),
  P("Người dùng mới chưa có lịch sử và bài hát mới chưa có tương tác khiến lọc cộng tác không áp dụng được. Các hướng xử lý: dùng độ phổ biến và độ mới; dùng thông tin nội dung (nghệ sĩ, thể loại, tiêu đề); **fold-in** – với người dùng có vài tương tác, ước lượng vector sở thích bằng trung bình (có trọng số) vector các bài họ đã nghe mà không cần huấn luyện lại mô hình."),
  H2("2.6. Quy trình phân tích thứ bậc (AHP)"),
  P("AHP do Saaty đề xuất giúp chuyển phán đoán định tính của chuyên gia thành trọng số định lượng. Chuyên gia so sánh từng cặp tiêu chí theo thang 1–9 (a_ij = 3 nghĩa là tiêu chí i quan trọng gấp 3 lần j), tạo ma trận A với a_ji = 1/a_ij. Trọng số là vector riêng ứng với trị riêng lớn nhất λ_max của A, chuẩn hoá tổng bằng 1. Độ nhất quán được kiểm tra bằng:"),
  EQ("CI = (λ_max − n)/(n − 1),     CR = CI / RI(n)"),
  P("với RI là chỉ số ngẫu nhiên (RI(5) = 1,12; RI(6) = 1,24). CR < 0,1 được xem là các phán đoán nhất quán."),
  H2("2.7. Học xếp hạng với LightGBM LambdaRank"),
  P("Học xếp hạng (Learning to Rank) huấn luyện mô hình trực tiếp cho mục tiêu xếp hạng các mục trong cùng một truy vấn. Có ba nhóm: theo điểm (pointwise), theo cặp (pairwise) và theo danh sách (listwise). **LambdaRank** là phương pháp theo cặp, trong đó gradient của mỗi cặp được nhân với mức thay đổi NDCG khi đổi chỗ hai mục, nhờ đó tối ưu gián tiếp NDCG."),
  P("**LightGBM** xây dựng tổ hợp cây quyết định theo kỹ thuật tăng cường gradient, với tăng trưởng cây theo lá và biểu đồ tần suất (histogram), cho tốc độ cao trên dữ liệu lớn. LightGBM hỗ trợ **biến phân loại gốc**: khi tách nút, các giá trị phân loại được chia thành hai nhóm tối ưu thay vì coi như số có thứ tự. Cây quyết định tự học được **tương tác phi tuyến** giữa các đặc trưng – điều mà phép cộng điểm có trọng số không làm được."),
  H2("2.8. Giải thích mô hình bằng SHAP"),
  P("SHAP dựa trên giá trị Shapley của lý thuyết trò chơi, phân rã điểm dự đoán của một mẫu thành tổng đóng góp của từng đặc trưng: f(x) = φ₀ + Σ φ_k. Với mô hình cây, SHAP được tính chính xác và nhanh (TreeSHAP). Đề tài dùng SHAP để (i) giải thích lý do gợi ý cho từng bài và (ii) đo “hệ số hiệu dụng” của từng nhóm đặc trưng bằng tỉ trọng trung bình |φ_k|."),
  H2("2.9. Phương pháp đánh giá"),
  H3("2.9.1. Độ đo"),
  B("**HitRate@K:** tỉ lệ truy vấn có bài đúng nằm trong K bài gợi ý. Khi mỗi truy vấn chỉ có một bài đúng, HitRate@K bằng Recall@K."),
  B("**Recall@K (theo người dùng):** tỉ lệ các bài đúng của một người (trong một tháng) nằm trong K bài gợi ý."),
  B("**NDCG@K:** DCG = Σ rel_i / log₂(i+1) chuẩn hoá theo DCG lý tưởng; bài đúng càng gần đầu danh sách càng được điểm cao."),
  H3("2.9.2. Đánh giá cuốn chiếu theo thời gian"),
  P("Chia ngẫu nhiên dữ liệu tương tác khiến mô hình được học từ tương lai để dự đoán quá khứ (rò rỉ thông tin). Đánh giá **cuốn chiếu (rolling-origin)** chọn một mốc thời gian; mô hình chỉ dùng dữ liệu trước mốc và được kiểm tra trên khoảng thời gian ngay sau mốc; mốc dịch dần theo từng tháng. Cách này mô phỏng đúng tình huống triển khai thực tế."),
  H3("2.9.3. Khoảng tin cậy và kiểm định ghép cặp"),
  P("Khoảng tin cậy 95% được ước lượng bằng **bootstrap theo người dùng** (lấy mẫu lại người dùng, 1.000 lần), vì các truy vấn của cùng một người không độc lập. Để so sánh hai hệ, tính **chênh lệch ghép cặp** trên cùng tập truy vấn; nếu khoảng tin cậy 95% của chênh lệch không chứa 0 thì khác biệt có ý nghĩa thống kê."),
];

// ───────── CHƯƠNG 3: DỮ LIỆU ─────────
const ch3 = [
  H1("CHƯƠNG 3. THU THẬP VÀ MÔ TẢ DỮ LIỆU"),
  H2("3.1. Nguồn dữ liệu và quy trình thu thập"),
  P("Dữ liệu được thu thập bằng YouTube Data API v3 theo bốn bước: (1) chọn 133 kênh âm nhạc Việt đa dạng thể loại (V-Pop, Rap, Bolero, Ballad, Dân ca – cải lương…); (2) lấy danh sách video và thông tin video của từng kênh (tiêu đề, ngày đăng, thời lượng, lượt xem tại thời điểm thu thập); (3) lấy toàn bộ bình luận gốc của các video từ 01/11/2024; (4) với những người đã bình luận, lấy các playlist công khai của họ và các video trong playlist. Quá trình thu thập sử dụng nhiều khoá API luân phiên do giới hạn hạn ngạch hằng ngày và có cơ chế lưu trạng thái để chạy tiếp khi bị gián đoạn. Tỉ lệ hoàn thành: 14.559/14.560 video có bình luận đã được thu thập đầy đủ."),
  TCAP("Bảng 3.1. Dữ liệu thô thu thập được"),
  TABLE([["Thành phần", "Số lượng", "Ghi chú"],
    ["Kênh âm nhạc", vn(S.n_channels), "Được chọn theo thể loại và mức độ hoạt động"],
    ["Video (bài hát) trong danh mục", vn(S.n_items), "Sau khi lọc video không phải âm nhạc"],
    ["Bình luận gốc (thô)", vn(S.raw_comments), "Trước khi lọc spam"],
    ["Người dùng được quét playlist", vn(S.raw_pl_users), "Người đã bình luận"],
    ["Playlist công khai", vn(S.raw_playlists), ""],
    ["Mục trong playlist", vn(S.raw_pl_items), "Một video trong một playlist"]], [2.6, 1.2, 3], { num: true }),
  H2("3.2. Cấu trúc dữ liệu sau xử lý"),
  P("Sau tiền xử lý, dữ liệu được tổ chức thành hai bảng chính: **bảng sự kiện** (mỗi dòng là một lần người dùng bình luận hoặc thêm một bài vào playlist) và **bảng bài hát**. Bảng 3.2 và 3.3 mô tả các trường dữ liệu."),
  TCAP("Bảng 3.2. Các trường của bảng sự kiện"),
  TABLE([["Trường", "Kiểu", "Mô tả"],
    ["user_id", "chuỗi", "Mã kênh YouTube của người dùng (định danh ẩn danh)"],
    ["video_id", "chuỗi", "Mã video – khoá nối với bảng bài hát"],
    ["ts", "thời gian", "Thời điểm sự kiện (UTC, quy đổi sang giờ Việt Nam khi phân tích)"],
    ["source", "phân loại", "comment (bình luận) hoặc playlist (thêm vào playlist)"],
    ["like_count, text_len", "số", "Số lượt thích và độ dài bình luận"],
    ["bulk", "logic", "Sự kiện thuộc lần thêm hàng loạt vào playlist (≥ 20 bài cùng lúc)"],
    ["hour, daypart", "số / phân loại", "Giờ và buổi: sáng (5–10h), trưa (11–13h), chiều (14–17h), tối (18–21h), khuya (22–4h)"],
    ["dow, weekend", "số / logic", "Thứ trong tuần; có phải thứ Bảy, Chủ nhật"],
    ["month, season", "số / phân loại", "Tháng; mùa (xuân 2–4, hạ 5–7, thu 8–10, đông 11–1)"],
    ["holiday", "phân loại", "Dịp lễ (Tết, Trung thu, Vu Lan, 30/4–1/5, 2/9, 20/10, 20/11, Giáng sinh, Valentine, 8/3, Tết dương lịch) hoặc rỗng"]], [1.6, 1.2, 4.2]),
  TCAP("Bảng 3.3. Các trường chính của bảng bài hát"),
  TABLE([["Trường", "Mô tả"],
    ["video_id, title", "Mã và tiêu đề video"],
    ["channel_id, artist", "Kênh phát hành (được xem là nghệ sĩ)"],
    ["genre", "Thể loại (13 nhóm), suy ra từ tiêu đề, mô tả và thể loại của kênh"],
    ["published_at", "Ngày phát hành – dùng để tính độ mới và loại bài chưa phát hành tại thời điểm gợi ý"],
    ["duration_s, views_at_crawl", "Thời lượng; lượt xem tại thời điểm thu thập"],
    ["is_karaoke, is_cover, is_remix, is_live, is_lyric, is_official", "Cờ dạng phát hành, nhận diện từ tiêu đề"]], [2.6, 4.4]),
  TCAP("Bảng 3.4. Dữ liệu mẫu – bảng sự kiện (mã người dùng đã rút gọn)"),
  TABLE([["user_id", "video_id", "Thời điểm (VN)", "Nguồn", "Buổi", "Cuối tuần", "Mùa", "Dịp lễ"]].concat(S.sample_events.map(r => r.map(x => x === "" ? "–" : x))), [1, 1.3, 1.6, 0.9, 0.7, 0.8, 0.6, 0.8], { size: 18 }),
  TCAP("Bảng 3.5. Dữ liệu mẫu – bảng bài hát"),
  TABLE([["video_id", "Nghệ sĩ (kênh)", "Thể loại", "Ngày phát hành", "Lượt xem"]].concat(S.sample_items), [1.3, 2.2, 1.4, 1.2, 1.2], { size: 20 }),
  H2("3.3. Định nghĩa tương tác"),
  P("Một **tương tác** (người u, bài i) được ghi nhận khi u bình luận hoặc thêm i vào playlist. Nhiều sự kiện của cùng một cặp được gộp thành một cạnh với các thuộc tính: thời điểm đầu tiên, thời điểm cuối cùng, số bình luận, số lần thêm playlist. Cách gộp này tạo ra " + vn(S.n_pairs) + " cặp (người, bài) khác nhau. Trong đánh giá, mỗi **truy vấn** là lần đầu tiên một người tương tác với một bài, kèm đúng thời điểm và ngữ cảnh lúc đó."),
];

// ───────── CHƯƠNG 4: EDA ─────────
const ch4 = [
  H1("CHƯƠNG 4. PHÂN TÍCH KHÁM PHÁ DỮ LIỆU"),
  H2("4.1. Quy mô và độ thưa"),
  TCAP("Bảng 4.1. Thống kê tổng quan sau làm sạch"),
  TABLE([["Chỉ số", "Giá trị"],
    ["Tổng số sự kiện", vn(S.n_events)], ["  – bình luận", vn(S.n_comment) + " (" + pc(S.n_comment / S.n_events) + ")"], ["  – thêm playlist", vn(S.n_playlist) + " (" + pc(S.n_playlist / S.n_events) + ")"],
    ["Số người nghe", vn(S.n_users)], ["Số bài có ít nhất một tương tác", vn(S.n_items_active) + " / " + vn(S.n_items)],
    ["Số cặp (người, bài) khác nhau", vn(S.n_pairs)], ["Mật độ ma trận người × bài", vn(100 * S.density, 4) + "%"],
    ["Số bài trung bình mỗi người", vn(S.user_mean, 2)], ["Số người trung bình mỗi bài", vn(S.item_mean, 1)]], [3, 2.5], { num: true }),
  P(`Ma trận tương tác cực kỳ thưa: mật độ chỉ ${vn(100 * S.density, 4)}%, tức trung bình mỗi người chỉ tương tác với ${vn(S.user_mean, 2)} bài. Đây là đặc điểm điển hình của dữ liệu bình luận: phần lớn người dùng chỉ bình luận một lần.`),
  H2("4.2. Phân bố hoạt động của người nghe và bài hát"),
  ...FIGURE("e2_phan_bo.png", "Hình 4.1. Phân bố số bài mỗi người nghe và số người nghe mỗi bài (thang log)"),
  P(`Cả hai phân bố đều có dạng **luỹ thừa (đuôi dài)** – các điểm gần thẳng hàng trên thang log–log (Hình 4.1). Về phía người nghe: ${pc(S.user_share["1"])} chỉ có 1 bài, ${pc(S.user_share["2-4"])} có 2–4 bài, ${pc(S.user_share["5-9"])} có 5–9 bài và chỉ ${pc(S.user_share["10+"])} (${vn(S.users_10plus)} người) có từ 10 bài trở lên. Về phía bài hát: trung vị là ${vn(S.item_q["0.5"])} người/bài nhưng phân vị 99% lên tới ${vn(S.item_q["0.99"])}; **1% bài hát phổ biến nhất chiếm ${pc(S.top1pct_item_share)} tổng số tương tác**.`),
  TCAP("Bảng 4.2. Phân vị số tương tác"),
  TABLE([["Phân vị", "Số bài / người", "Số người / bài"], ["50%", vn(S.user_q["0.5"]), vn(S.item_q["0.5"])], ["75%", vn(S.user_q["0.75"]), vn(S.item_q["0.75"])],
    ["90%", vn(S.user_q["0.9"]), vn(S.item_q["0.9"])], ["99%", vn(S.user_q["0.99"]), vn(S.item_q["0.99"])]], [2, 2, 2], { num: true }),
  P("Hệ quả cho mô hình: phần lớn người dùng không đủ lịch sử để học sở thích riêng, nên hệ thống bắt buộc phải có cơ chế khởi đầu lạnh; đồng thời cần chống thiên lệch về các bài quá phổ biến."),
  H2("4.3. Hoạt động theo thời gian"),
  ...FIGURE("e1_theo_thang.png", "Hình 4.2. Số sự kiện theo tháng (11/2024 – 10/2026)"),
  P(`Số sự kiện dao động mạnh theo tháng: cao nhất tháng ${S.month_max[0].slice(5)}/${S.month_max[0].slice(0, 4)} (${vn(S.month_max[1])} sự kiện), thấp nhất tháng ${S.month_min[0].slice(5)}/${S.month_min[0].slice(0, 4)} (${vn(S.month_min[1])}). Các đỉnh trùng với thời điểm các nghệ sĩ lớn phát hành sản phẩm mới hoặc các chương trình âm nhạc truyền hình phát sóng – cho thấy hoạt động bình luận bị chi phối bởi **sự kiện phát hành** hơn là thói quen nghe đều đặn. Bình luận chiếm tuyệt đại đa số; sự kiện playlist chỉ chiếm ${pc(S.n_playlist / S.n_events)}.`),
  H2("4.4. Hoạt động theo buổi và ngày trong tuần"),
  ...FIGURE("e3_buoi_thu.png", "Hình 4.3. Tỉ lệ sự kiện theo thứ và buổi trong ngày (%)", 13),
  P(`Buổi **tối** (18–21h) chiếm tỉ lệ cao nhất (${pc(S.daypart_share.toi)}), tiếp theo là khuya (${pc(S.daypart_share.khuya)}), sáng (${pc(S.daypart_share.sang)}), chiều (${pc(S.daypart_share.chieu)}) và trưa (${pc(S.daypart_share.trua)}). Cuối tuần chiếm ${pc(S.weekend_share)} sự kiện, cao hơn tỉ lệ kỳ vọng 2/7 ≈ 28,6%; đặc biệt **Chủ nhật** có hoạt động cao ở mọi buổi từ trưa đến tối. Các sự kiện rơi vào dịp lễ chiếm ${pc(S.holiday_share)}.`),
  H2("4.5. Thể loại"),
  ...FIGURE("e4_the_loai.png", "Hình 4.4. Tỉ lệ số bài và tỉ lệ sự kiện theo thể loại"),
  TCAP("Bảng 4.3. Phân bố thể loại"),
  TABLE([["Thể loại", "% số bài", "% sự kiện"]].concat(S.genre_table.map(r => [r[0], vn(r[1], 1), vn(r[2], 1)])), [3, 1.5, 1.5], { num: true }),
  P("V-Pop chiếm phần lớn sự kiện dù tỉ lệ số bài thấp hơn – một bài V-Pop trung bình nhận nhiều tương tác hơn hẳn các thể loại khác. Ngược lại, các thể loại như Bolero, Dân ca – cải lương có nhiều bài nhưng mỗi bài ít tương tác. Sự mất cân đối này khiến đặc trưng “thể loại” ít phân biệt giữa các bài phổ biến (phần lớn đều là V-Pop)."),
  H2("4.6. Kênh nổi bật"),
  ...FIGURE("e5_top_kenh.png", "Hình 4.5. 12 kênh có nhiều sự kiện nhất", 14),
  P("Một số kênh dẫn đầu là kênh của **chương trình truyền hình âm nhạc** hoặc **hãng đĩa** (tổng hợp nhiều nghệ sĩ), bên cạnh các nghệ sĩ có cộng đồng fan lớn. Điều này cần lưu ý khi phân tích theo nghệ sĩ: kênh tổng hợp không đại diện cho một nghệ sĩ cụ thể."),
  H2("4.7. Độ mới của bài khi được quan tâm"),
  ...FIGURE("e6_tuoi_bai.png", "Hình 4.6. Phân bố tuổi bài hát tại thời điểm người nghe tương tác lần đầu"),
  P(`Đây là phát hiện quan trọng nhất của phân tích khám phá: **${pc(S.age_q.le1)} cặp (người, bài) bắt đầu trong vòng 1 ngày sau khi bài phát hành**, ${pc(S.age_q.le7)} trong vòng 7 ngày và ${pc(S.age_q.le30)} trong vòng 30 ngày; trung vị chỉ ${vn(S.age_q.median, 1)} ngày. Chỉ ${pc(S.age_q.gt365)} tương tác dành cho bài đã phát hành trên một năm. Người dùng bình luận chủ yếu khi video vừa ra mắt – hành vi mang tính **“fandom”**: theo dõi nghệ sĩ và phản hồi ngay khi có sản phẩm mới.`),
  H2("4.8. Nhận xét và hệ quả cho thiết kế"),
  B("**Dữ liệu rất thưa, đuôi dài:** cần cơ chế khởi đầu lạnh cho người dùng (69,5% chỉ có 1 bài) và cho bài hát mới."),
  B("**Độ mới chi phối hành vi:** mô hình phải tính độ mới theo đúng thời điểm gợi ý; chỉ số đánh giá sẽ thưởng cho hệ nào đẩy bài mới."),
  B("**Tính fandom:** tiêu chí “bài mới của nghệ sĩ người nghe đã theo dõi” sẽ là tín hiệu mạnh."),
  B("**Ngữ cảnh thời gian có biến động** (tối, Chủ nhật, dịp lễ) – đáng để kiểm tra vai trò trong gợi ý."),
  B("**Kênh tổng hợp** cần được loại khi phân tích theo nghệ sĩ (gợi ý hợp tác)."),
];

// ───────── CHƯƠNG 5: TIỀN XỬ LÝ ─────────
const spamName = { "1_khong_author": "Thiếu tác giả", "2_ngoai_cua_so": "Ngoài khoảng thời gian nghiên cứu", "3_ngoai_catalog": "Video ngoài danh mục", "4_chu_kenh_nghe_si": "Chủ kênh / nghệ sĩ tự bình luận",
  "5_link_sdt_quang_cao": "Chứa link, số điện thoại, từ khoá quảng cáo", "6_copy_paste": "Sao chép nội dung hàng loạt", "7_bot_burst": "Bình luận dồn dập (bot)", "8_qua_nhieu_video": "Tài khoản tương tác quá nhiều video" };
const spamDesc = { "1_khong_author": "Không xác định được người bình luận", "2_ngoai_cua_so": "Trước 01/11/2024 hoặc sau 31/10/2026", "3_ngoai_catalog": "Video không thuộc 133 kênh",
  "4_chu_kenh_nghe_si": "Không phản ánh sở thích người nghe", "5_link_sdt_quang_cao": "Mẫu link, số điện thoại, từ khoá kiếm tiền/quảng cáo",
  "6_copy_paste": "Cùng nội dung ≥ 30 ký tự trên ≥ 5 video; hoặc ≥ 40 ký tự trên ≥ 5 video của ≥ 3 kênh", "7_bot_burst": "≥ 10 video khác nhau trong 10 phút",
  "8_qua_nhieu_video": "Tương tác với hơn 150 video khác nhau" };
const ch5 = [
  H1("CHƯƠNG 5. TIỀN XỬ LÝ VÀ THIẾT KẾ ĐÁNH GIÁ"),
  H2("5.1. Lọc bình luận spam"),
  P("Bình luận trên YouTube chứa nhiều nhiễu: quảng cáo, bot, tài khoản sao chép nội dung. Đề tài xây dựng bộ 8 luật lọc áp dụng tuần tự (Bảng 5.1). Một bình luận bị loại khi vi phạm bất kỳ luật nào."),
  TCAP("Bảng 5.1. Kết quả lọc bình luận theo từng luật"),
  TABLE([["Luật", "Điều kiện", "Số bị loại", "% tổng"]].concat(Object.keys(spamName).map(k => [spamName[k], spamDesc[k], vn(sp[k]["bị loại"]), vn(sp[k]["% tổng"], 2) + "%"]))
    .concat([["**Còn lại**", "", "**" + vn(sp["CÒN LẠI"]["bị loại"]) + "**", "**" + vn(sp["CÒN LẠI"]["% tổng"], 2) + "%**"]]), [2.2, 3.4, 1.1, 0.9], { size: 20 }),
  ...FIGURE("e7_spam.png", "Hình 5.1. Số bình luận bị loại theo từng luật", 14),
  P(`Sau lọc, ${pc(S.cfg.kept_comment_share, 2)} bình luận được giữ lại. Trong quá trình xây dựng, luật “bot dồn dập” ban đầu đếm số **bình luận** trong cửa sổ 10 phút và đã loại nhầm khoảng 17% bình luận – do fan thường bình luận liên tục trên **cùng một** MV khi ra mắt. Luật được sửa thành đếm số **video khác nhau**, giảm tỉ lệ loại xuống còn 0,17%. Các từ khoá dễ gây nhầm (“đầu tư”, “thu nhập”) cũng được loại khỏi danh sách quảng cáo.`),
  H2("5.2. Gắn ngữ cảnh thời gian"),
  P("Thời điểm được quy đổi sang giờ Việt Nam (UTC+7) rồi gắn bốn chiều ngữ cảnh. Dịp lễ âm lịch dùng ngày dương lịch tương ứng từng năm: Tết Nguyên đán (29/01/2025, 17/02/2026; cửa sổ ±7 ngày), Trung thu (06/10/2025, 25/09/2026; ±1 ngày), Vu Lan (06/09/2025, 27/08/2026; ±1 ngày). Các dịp dương lịch: Tết dương lịch (31/12–01/01), Valentine (14/2), Quốc tế Phụ nữ (8/3), 30/4–1/5, Quốc khánh (2/9), Phụ nữ Việt Nam (20/10), Nhà giáo (20/11), Giáng sinh (24–25/12)."),
  H2("5.3. Xây dựng cạnh và trọng số"),
  P("Các sự kiện của cùng cặp (người, bài) được gộp thành một cạnh. Với mỗi tháng kiểm tra, **chỉ các sự kiện trước mốc** được dùng để tính thuộc tính cạnh (thời điểm cuối, số bình luận), tránh rò rỉ. Đồ thị huấn luyện giữ bài có ít nhất 5 người và người có ít nhất 2 bài; các cạnh thêm playlist hàng loạt (≥ 20 bài một lần) được giảm trọng số còn 0,5 vì ít phản ánh sở thích có chủ đích."),
  H2("5.4. Lựa chọn cách chia dữ liệu"),
  P("Bảy cách chia được thử nghiệm với cùng các mô hình cơ sở để đo mức rò rỉ thông tin. Bảng 5.2 trình bày Recall@20 của luật “nghệ sĩ quen + phổ biến” cùng hai chỉ số rò rỉ: tỉ lệ lịch sử huấn luyện xảy ra **sau** mốc của người dùng, và tỉ lệ cạnh kiểm tra xảy ra **trước** tương tác cuối cùng trong lịch sử."),
  TCAP("Bảng 5.2. So sánh bảy cách chia dữ liệu"),
  TABLE([["Cách chia", "Recall@20", "% lịch sử sau mốc", "% test trước tương tác cuối", "Người kiểm tra"]].concat(S.splits.map(r => [r[0], vn(r[1], 3), vn(r[2], 1) + "%", vn(r[3], 1) + "%", vn(r[4])])), [2.2, 1, 1.2, 1.4, 1.1], { num: true, size: 20 }),
  P("Chia **ngẫu nhiên** có 58% lịch sử xảy ra sau mốc và 88% cạnh kiểm tra xảy ra trước tương tác cuối – tức mô hình “nhìn thấy tương lai”. Bảng 5.3 cho thấy hệ quả: cùng một luật “phổ biến”, khi được tính trên toàn bộ lịch sử (có rò rỉ) cho kết quả cao hơn nhiều so với khi chỉ dùng dữ liệu đến mốc."),
  TCAP("Bảng 5.3. Ảnh hưởng của rò rỉ: Recall@20 của luật phổ biến"),
  TABLE([["Cách chia", "Phổ biến (toàn lịch sử)", "Phổ biến (đến mốc)"]].concat(S.split_leak.map(r => [r[0], vn(r[1], 3), vn(r[2], 3)])), [2.6, 2, 2], { num: true }),
  P("Đề tài chọn **cuốn chiếu theo tháng**: không có rò rỉ, mô phỏng đúng triển khai thực tế. Các tháng **01–04/2026** dùng để chỉnh tham số, các tháng **05–10/2026** dùng để báo cáo kết quả. Bảng 5.4 trình bày quy mô đồ thị và tập kiểm tra theo từng tháng."),
  TCAP("Bảng 5.4. Quy mô đồ thị huấn luyện và tập kiểm tra theo tháng"),
  TABLE([["Tháng", "Cạnh đồ thị", "Người", "Bài", "Cặp mới trong tháng", "Cặp kiểm tra (trong đồ thị)", "% cặp mới của người ngoài đồ thị"]]
    .concat(ws.map(r => [r[0].slice(5) + "/" + r[0].slice(0, 4), vn(r[1]), vn(r[2]), vn(r[3]), vn(r[4]), vn(r[5]), vn(r[7], 1) + "%"])), [1, 1.2, 1, 0.8, 1.2, 1.3, 1.3], { num: true, size: 18 }),
  P("Chỉ khoảng 6–13% cặp mới trong mỗi tháng thuộc về người và bài đã có trong đồ thị huấn luyện; **55–71% cặp mới thuộc về người dùng ngoài đồ thị** (người mới hoặc quá ít lịch sử). Vì vậy, ngoài đánh giá LightGCN trên phần “trong đồ thị”, đề tài đánh giá toàn hệ thống trên **mọi truy vấn** – kể cả người mới và bài mới."),
];

// ───────── CHƯƠNG 6: MÔ HÌNH ─────────
const wRow = (name, w) => [name].concat(w.map(x => vn(x, 3)));
const ch6 = [
  H1("CHƯƠNG 6. MÔ HÌNH VÀ KIẾN TRÚC HỆ THỐNG"),
  H2("6.1. Kiến trúc tổng thể"),
  ...FIGURE("h5_kientruc.png", "Hình 6.1. Kiến trúc tổng thể của hệ thống"),
  P("Hệ thống gồm ba phân hệ dùng chung dữ liệu: **(A) gợi ý bài hát** – lõi của hệ thống, gồm mô hình LightGCN học “gu” người nghe, tầng ứng viên và mô hình xếp hạng; **(B) lịch biên tập theo dịp lễ**; **(C) gợi ý hợp tác nghệ sĩ**. Cả ba được đưa lên một giao diện web DSS."),
  H2("6.2. Các phương án cơ sở"),
  TCAP("Bảng 6.1. Các phương án cơ sở dùng để so sánh"),
  TABLE([["Phương án", "Cách gợi ý"],
    ["Phổ biến", "Bài có nhiều người tương tác nhất trong lịch sử"],
    ["Hot 30 ngày", "Bài có nhiều tương tác nhất trong 30 ngày gần nhất"],
    ["Nghệ sĩ quen + phổ biến", "Bài phổ biến nhất của các nghệ sĩ người đó đã nghe"],
    ["Nghệ sĩ quen → bài mới", "Bài mới nhất của các nghệ sĩ người đó đã nghe; nếu không có thì bài mới nhất nói chung"]], [2, 5]),
  H2("6.3. LightGCN với trọng số cạnh động"),
  P("LightGCN chuẩn coi mọi cạnh như nhau. Đề tài đề xuất gán trọng số cho cạnh (u, i) phản ánh cường độ và **độ gần đây** của tương tác:"),
  EQ("w(u,i) = max( 0,5^(Δt / h), 0,05 ) × ( 1 + ln(1 + n_comment) ) × b_playlist × b_bulk"),
  P("trong đó Δt là số ngày từ tương tác cuối đến mốc, h là **chu kỳ bán rã** (half-life), b_playlist = 1,5 nếu có thêm playlist, b_bulk = 0,5 nếu chỉ thêm hàng loạt. Ma trận kề được chuẩn hoá đối xứng theo trọng số; khi lấy mẫu cạnh dương cho BPR, xác suất chọn cạnh tỉ lệ với w. Như vậy, sở thích gần đây có ảnh hưởng lớn hơn sở thích cũ."),
  TCAP("Bảng 6.2. Siêu tham số LightGCN"),
  TABLE([["Siêu tham số", "Giá trị", "Cách chọn"], ["Số chiều vector", "64", "Mặc định của LightGCN"], ["Số lớp lan truyền L", "3", "Mặc định"],
    ["Tốc độ học", "10⁻³ (Adam)", "Mặc định"], ["Hệ số điều chuẩn", "10⁻⁴", "Mặc định"], ["Kích thước lô", "4.096", "Theo bộ nhớ GPU"],
    ["Half-life h", "{không, 60, 180} ngày → 60", "Chỉnh trên tháng 01–04"], ["Số epoch", "{10, 20, 30, 45, 60} → 60 (thường), 30 (động)", "Chỉnh trên tháng 01–04"]], [2, 2.6, 2]),
  P("Người dùng không có trong đồ thị (1–4 bài) được gán vector bằng **fold-in**: trung bình có trọng số (theo độ gần đây) vector các bài họ đã nghe."),
  H2("6.4. Hệ gợi ý ba tầng kết hợp AHP"),
  H3("6.4.1. Ba tầng xử lý"),
  B("**Tầng 1 – phân nhánh người nghe** theo số bài đã tương tác trước mốc: *mới* (0 bài), *ít* (1–4 bài), *đủ* (≥ 5 bài)."),
  B("**Tầng 2 – ứng viên:** toàn bộ bài đã phát hành trước thời điểm truy vấn, trừ bài người đó đã nghe."),
  B("**Tầng 3 – xếp hạng:** điểm = tổng có trọng số của 6 tiêu chí; giới hạn tối đa 3 bài mỗi nghệ sĩ trong top-20 để đảm bảo đa dạng."),
  H3("6.4.2. Sáu tiêu chí"),
  TCAP("Bảng 6.3. Các tiêu chí chấm điểm (chuẩn hoá về [0, 1])"),
  TABLE([["Tiêu chí", "Cách tính"],
    ["Liên quan (CF)", "Tích vô hướng vector người – bài của LightGCN động, chuẩn hoá min–max theo người"],
    ["Nghệ sĩ quen", "log(1 + số bài của nghệ sĩ đã nghe) / log(1 + mức cao nhất của người đó)"],
    ["Bài mới của nghệ sĩ quen", "1[đã từng nghe nghệ sĩ] × độ mới"],
    ["Độ mới", "exp(−tuổi bài / 60 ngày), tính tại đúng thời điểm truy vấn"],
    ["Độ hot", "log(1 + số lượt trong 30 ngày ngay trước ngày truy vấn), chuẩn hoá theo bài hot nhất"],
    ["Hợp ngữ cảnh", "sigmoid(Σ log-lift của bài theo buổi, cuối tuần, mùa, dịp lễ)"]], [2, 5]),
  H3("6.4.3. Mức hợp ngữ cảnh của bài"),
  P("Với mỗi chiều ngữ cảnh d và giá trị v (ví dụ buổi = tối), mức tăng (lift) của bài i được tính bằng tỉ số giữa số lượt thực tế và số lượt kỳ vọng nếu bài được nghe đều mọi lúc, làm mượt theo thứ bậc chung → nghệ sĩ → bài:"),
  EQ("lift_a(v) = (o_a(v) + K_a) / (e_a(v) + K_a),     lift_i(v) = (o_i(v) + K_i · lift_a(v)) / (e_i(v) + K_i)"),
  P("trong đó o là số lượt quan sát, e = n × P(v) là số lượt kỳ vọng, K_a = 20 và K_i = 10 là hệ số làm mượt. Bài có ít dữ liệu được kéo về mức của nghệ sĩ; bài **mới chưa có lượt** dùng hoàn toàn mức của nghệ sĩ. Riêng dịp lễ, bài có **từ khoá của dịp trong tiêu đề** (ví dụ “Tết”, “Xuân”, “Vu Lan”, “Giáng sinh”) được nhân thêm mức tăng của nhóm bài cùng từ khoá ở các năm trước, giúp nhận diện bài mới ra đúng dịp."),
  H3("6.4.4. Trọng số AHP chuyên gia"),
  P("Ma trận so sánh cặp được xây dựng cho từng nhánh, phản ánh đặc điểm fandom (bài mới của nghệ sĩ quen quan trọng nhất). Nhánh mới chỉ có 3 tiêu chí (không có CF và nghệ sĩ quen). Tất cả ma trận đạt CR < 0,1 (0,000; 0,006; 0,006)."),
  TCAP("Bảng 6.4. Trọng số AHP chuyên gia theo nhánh"),
  TABLE([["Nhánh"].concat(CRIT), wRow("Mới", W.W_EXPERT[0]), wRow("Ít", W.W_EXPERT[1]), wRow("Đủ", W.W_EXPERT[2])], [1, 1, 1.1, 1.3, 0.9, 0.9, 1], { num: true }),
  H3("6.4.5. Trọng số hiệu chỉnh từ dữ liệu và hệ số ngữ cảnh λ"),
  P("Song song với AHP, trọng số được **hiệu chỉnh từ dữ liệu**: thử 157 bộ trọng số (bộ chuyên gia, 6 bộ mẫu và 150 bộ sinh ngẫu nhiên theo phân phối Dirichlet) trên mẫu 20.000 truy vấn mỗi tháng của 01–04/2026, cùng cách xếp hạng với khi báo cáo (top-100, giới hạn 3 bài/nghệ sĩ, lấy top-20); mỗi nhánh giữ bộ có HitRate cao nhất. Sau đó chọn hệ số λ trong {0; 0,25; 0,5; 1; 2; 4; 8}: trọng số ngữ cảnh = λ × 0,1."),
  H2("6.5. Mô hình xếp hạng học ngữ cảnh cá nhân"),
  H3("6.5.1. Phân tích tính cá nhân của ngữ cảnh"),
  P(`Trước khi thiết kế, đề tài kiểm tra xem ngữ cảnh có mang tính cá nhân không, trên ${vn(S.users_10plus)} người nghe có ít nhất 10 bài, so sánh với giả thuyết không bằng hoán vị ngẫu nhiên (Bảng 6.5).`),
  TCAP("Bảng 6.5. Kiểm tra tính cá nhân của ngữ cảnh"),
  TABLE([["Câu hỏi", "Kết quả", "Hệ quả thiết kế"],
    ["Mỗi người có giờ nghe riêng?", "Độ lệch KL khỏi phân bố chung gấp 2,3 lần ngẫu nhiên (cuối tuần: 2,6 lần); buổi chủ đạo lặp lại giữa hai nửa lịch sử ở 40% người (ngẫu nhiên 22%)", "Thói quen giờ giấc cá nhân có thật"],
    ["Cùng một người, buổi khác nhau nghe nghệ sĩ khác nhau?", "Thông tin tương hỗ dư +19% (buổi), +24% (cuối tuần) so với hoán vị", "Thêm đặc trưng nghệ sĩ × buổi cá nhân"],
    ["… nghe thể loại khác nhau?", "Dư +9% (buổi), +11% (cuối tuần)", "Thêm đặc trưng thể loại × buổi cá nhân"],
    ["Sở thích bài mới ổn định?", "Tương quan nửa đầu – nửa sau 0,59; phân vị 10/50/90% là 29%/83%/100%", "Thêm đặc trưng “sở thích bài mới”"],
    ["Dịp lễ mang tính cá nhân?", "Tương quan 0,11", "Dịp lễ giữ ở mức bài"],
    ["Đoán thô thể loại theo buổi", "0,748 < 0,806 (đoán theo thể loại chung)", "Phải làm mượt về mức chung của người đó"]], [2, 3, 2], { size: 20 }),
  H3("6.5.2. Kiến trúc hai tầng"),
  B("**Tầng ứng viên:** hợp của top-60 bài theo ba cách chấm (ba tầng – hiệu chỉnh, ba tầng – AHP chuyên gia, nghệ sĩ quen → bài mới), được khoảng 100–180 bài mỗi truy vấn."),
  B("**Tầng xếp hạng:** LightGBM LambdaRank chấm điểm từng bài ứng viên dựa trên 31 đặc trưng; giới hạn 3 bài/nghệ sĩ khi lấy top-20."),
  P("LightGCN và mô hình xếp hạng được huấn luyện **tách hai tầng**: điểm CF của LightGCN là một đặc trưng đầu vào. Lý do: đồ thị đã huấn luyện rất tốn kém, dữ liệu ngữ cảnh của mỗi người rất thưa – đưa vào đồ thị sẽ làm loãng tín hiệu CF – trong khi cây quyết định học tốt các tương tác phi tuyến giữa ngữ cảnh, người và bài."),
  H3("6.5.3. Đặc trưng"),
  TCAP("Bảng 6.6. 31 đặc trưng của mô hình xếp hạng"),
  TABLE([["Nhóm", "Đặc trưng"],
    ["Gu (CF)", "Điểm liên quan LightGCN; gu thể loại của người (tỉ lệ thể loại đã nghe so với chung); có vector CF hay không"],
    ["Nghệ sĩ quen", "Mức nghe nghệ sĩ; đã từng nghe nghệ sĩ; tỉ lệ nghệ sĩ trong lịch sử; mức gần đây của lần nghe nghệ sĩ cuối (exp(−ngày/30))"],
    ["Độ mới", "Độ mới; tuổi bài (log); bài mới của nghệ sĩ quen; sở thích bài mới của người; sở thích bài mới × độ mới"],
    ["Độ hot, phổ biến", "Độ hot 30 ngày; độ phổ biến lịch sử (log)"],
    ["Người, bài", "Nhánh người nghe*; số bài đã nghe (log); thể loại bài*"],
    ["Ngữ cảnh chung", "Mức hợp buổi, ngày trong tuần, mùa, dịp lễ của bài; có từ khoá dịp lễ; ngữ cảnh thô của truy vấn: buổi*, ngày*, mùa*, dịp lễ*"],
    ["Ngữ cảnh cá nhân", "Người này nghe thể loại / nghệ sĩ của bài vào buổi / ngày hiện tại nhiều hơn mức thường của chính họ bao nhiêu (4 đặc trưng, làm mượt β = 5); mức hoạt động của người vào buổi này"]], [1.4, 5.6], { size: 20 }),
  SRC("* biến phân loại (categorical) của LightGBM."),
  P("Đặc trưng ngữ cảnh cá nhân, ví dụ thể loại × buổi, được tính như sau (n là số lượt của người trước mốc, P_u(g) là tỉ lệ thể loại g của người đã làm mượt về mức chung):"),
  EQ("ca_nhan(g, c) = log[ ( n_u(g,c) + β·P_u(g) ) / ( n_u(c) + β ) / P_u(g) ]"),
  H2("6.6. Lịch biên tập theo dịp lễ"),
  P("Với mỗi dịp, hệ thống: (i) nhận diện nhóm bài có từ khoá của dịp trong tiêu đề và đo mức tăng lượt nghe trong dịp so với kỳ vọng; (ii) xếp hạng các bài đã có lịch sử theo mức tăng trong dịp; (iii) vẽ đường cong lượt nghe ±14 ngày quanh ngày lễ qua các năm (chỉ tính bài đã phát hành trước dịp ít nhất 60 ngày để tách hiệu ứng ra mắt); (iv) gợi ý thể loại phù hợp từng khung giờ; (v) kiểm chứng: các bài tăng mạnh ở năm trước có tiếp tục tăng ở năm sau không."),
  H2("6.7. Gợi ý hợp tác nghệ sĩ"),
  P("**Fan** của nghệ sĩ là người tương tác với ít nhất 2 bài khác nhau của nghệ sĩ đó trong 12 tháng gần nhất. 29 kênh tổng hợp/show và 18 kênh nhạc tạo bằng AI (nhận diện qua tên kênh và tỉ lệ tiêu đề ghi rõ làm bằng AI) được loại, còn 86 nghệ sĩ. Với nghệ sĩ A, đối tác B được xếp theo **số fan mới mang lại** (fan của B chưa là fan của A), tổng fan hoặc lượt tương tác; kèm theo số fan chung, chỉ số nghe chéo (lift) và mức hợp gu (cosine giữa vector nghệ sĩ, là trung bình vector LightGCN các bài)."),
  H2("6.8. Giao diện web DSS"),
  P("Hệ thống web gồm máy chủ FastAPI dùng lại toàn bộ mã tính toán và giao diện HTML/JavaScript tự xây dựng, gồm các trang:"),
  B("**Người dùng demo:** tạo người dùng, chọn thể loại yêu thích, tìm bài (có dấu/không dấu), bấm Xem để ghi vào lịch sử phiên; hồ sơ (gu fold-in, nghệ sĩ quen, nhánh, thói quen) cập nhật tức thì và mô hình xếp hạng lại (dưới 0,1 giây)."),
  B("**Gợi ý cho người nghe:** chọn người dùng thật, thời điểm, ngữ cảnh, chiến lược; đánh dấu bài người đó thật sự nghe trong 7 ngày sau; so sánh các chiến lược."),
  B("**Lịch biên tập dịp lễ**, **gợi ý hợp tác**, **kết quả đánh giá** và trang **giải thích cơ chế**."),
  P("Đặc trưng tính trên web được kiểm tra khớp tuyệt đối (sai khác bằng 0 ở cả 31 đặc trưng) với lúc huấn luyện."),
];

// ───────── CHƯƠNG 7: HUẤN LUYỆN ─────────
const tunRows = S2.tuning.map(r => [r[0] === "none" ? "không" : r[0] + " ngày", r[1], vn(r[2], 4), vn(r[3], 4), vn(r[4] / 60, 1)]);
const ch7 = [
  H1("CHƯƠNG 7. QUÁ TRÌNH HUẤN LUYỆN"),
  H2("7.1. Môi trường"),
  TCAP("Bảng 7.1. Môi trường thực nghiệm"),
  TABLE([["Thành phần", "Cấu hình"], ["Nền tảng", "Kaggle Notebooks (chạy nền, tối đa 12 giờ); Google Colab cho phân tích nhẹ"], ["GPU", "NVIDIA Tesla T4 (16 GB)"],
    ["Thư viện", "PyTorch (LightGCN), LightGBM 4.6, pandas, NumPy, SciPy, scikit-learn, PuLP, NetworkX"], ["Web", "FastAPI, Uvicorn, HTML/CSS/JavaScript, Chart.js"]], [1.6, 5]),
  H2("7.2. Huấn luyện LightGCN"),
  H3("7.2.1. Chỉnh half-life và số epoch"),
  P("Với mỗi tháng 01–04/2026, LightGCN được huấn luyện lại từ đầu chỉ trên dữ liệu trước tháng đó, với ba giá trị half-life, đánh giá ở các epoch 10, 20, 30, 45, 60. Hình 7.1 và Bảng 7.2 trình bày Recall@20 trung bình bốn tháng."),
  ...FIGURE("t1_lightgcn_epoch.png", "Hình 7.1. Recall@20 theo epoch và half-life (trung bình tháng 01–04/2026)", 13.5),
  TCAP("Bảng 7.2. Kết quả chỉnh tham số LightGCN (trung bình 4 tháng)"),
  TABLE([["Half-life", "Epoch", "Recall@20", "NDCG@20", "Thời gian đến epoch (phút)"]].concat(tunRows), [1.4, 1, 1.3, 1.3, 1.4], { num: true, size: 20 }),
  P("Half-life 60 ngày cho kết quả tốt nhất ở mọi epoch và đạt đỉnh sớm ở epoch 30 (0,355), sau đó giảm nhẹ do quá khớp. Không dùng suy giảm thời gian thì Recall tăng chậm và vẫn còn tăng ở epoch 60 (0,322). Do đó chọn: LightGCN thường 60 epoch, LightGCN động half-life 60 ngày, 30 epoch. Mỗi lần huấn luyện 60 epoch mất 13–18 phút trên T4 tuỳ kích thước đồ thị."),
  H3("7.2.2. Huấn luyện cuốn chiếu theo từng tháng"),
  P("Với tham số đã chọn, cả hai mô hình được huấn luyện lại cho từng tháng 01–10/2026. Thời gian mỗi tháng tăng từ khoảng 20 phút (tháng 01) đến 61 phút (tháng 10) do đồ thị lớn dần (Bảng 5.4); toàn bộ quá trình chỉnh tham số và huấn luyện mất khoảng 8,7 giờ."),
  ...FIGURE("t2_lightgcn_thang.png", "Hình 7.2. Recall@20 theo tháng của LightGCN và luật nghệ sĩ quen"),
  TCAP("Bảng 7.3. Recall@20 theo tháng"),
  TABLE([["Tháng"].concat(["01", "02", "03", "04", "05", "06", "07", "08", "09", "10"]), ...Object.entries(S.lg_month).map(([k, v]) => [k].concat(v.map(x => vn(x, 3))))], [1.8, .8, .8, .8, .8, .8, .8, .8, .8, .8, .8], { num: true, size: 18 }),
  P("LightGCN động **thắng ở cả 10/10 tháng**; mức tăng lớn nhất ở tháng 07–08 (+6,2 và +8,5 điểm so với LightGCN thường) – giai đoạn gu thay đổi nhanh, đúng nơi trọng số thời gian phát huy tác dụng."),
  H2("7.3. Hiệu chỉnh trọng số hệ ba tầng"),
  ...FIGURE("t3_hieu_chinh.png", "Hình 7.3. HitRate@20 của 157 bộ trọng số thử nghiệm theo nhánh (tháng 01–04)", 13.5),
  TCAP("Bảng 7.4. Kết quả hiệu chỉnh trọng số trên tháng 01–04/2026"),
  TABLE([["Nhánh", "AHP chuyên gia", "Trung vị 157 bộ", "Bộ tốt nhất"]].concat(["mới", "ít", "đủ"].map(g => [g, vn(S.calib[g][0], 3), vn(S.calib[g][2], 3), vn(S.calib[g][1], 3)])), [1.4, 1.6, 1.6, 1.6], { num: true }),
  P("Bộ trọng số chuyên gia nằm ở mức khá nhưng thấp hơn bộ tốt nhất 10–21 điểm. Bộ được chọn dồn trọng số cho **độ mới** (67% ở nhánh ít/đủ, 92% ở nhánh mới) – phù hợp với phát hiện ở Mục 4.7. Bảng 7.5 trình bày trọng số sau hiệu chỉnh."),
  TCAP("Bảng 7.5. Trọng số sau hiệu chỉnh"),
  TABLE([["Nhánh"].concat(CRIT), wRow("Mới", W.W_FINAL[0]), wRow("Ít", W.W_FINAL[1]), wRow("Đủ", W.W_FINAL[2])], [1, 1, 1.1, 1.3, 0.9, 0.9, 1], { num: true }),
  ...FIGURE("t4_lambda.png", "Hình 7.4. HitRate@20 theo hệ số ngữ cảnh λ (tháng 01–04)", 12.5),
  P("Tăng λ làm HitRate **giảm** ở cả ba nhánh (Hình 7.4) nên λ* = 0: khi độ mới và độ hot đã được tính đúng theo thời điểm truy vấn, cộng thêm điểm ngữ cảnh theo cách tuyến tính không cải thiện kết quả."),
  H2("7.4. Huấn luyện mô hình xếp hạng"),
  H3("7.4.1. Tạo dữ liệu huấn luyện"),
  P("Với mỗi tháng 01–04/2026, lấy ngẫu nhiên 25.000 truy vấn; với mỗi truy vấn, sinh tập ứng viên và tính 31 đặc trưng. Nhãn = 1 cho bài người đó thật sự tương tác, 0 cho 40 bài ứng viên ngẫu nhiên khác. Truy vấn mà bài thật không nằm trong ứng viên bị bỏ (tầng xếp hạng không thể cứu được)."),
  TCAP("Bảng 7.6. Dữ liệu huấn luyện mô hình xếp hạng"),
  TABLE([["Tháng", "Truy vấn", "Bài thật trong ứng viên", "Số dòng", "Vai trò"],
    ["01/2026", "25.000", "69,8%", "715.778", "Huấn luyện"], ["02/2026", "25.000", "71,0%", "727.668", "Huấn luyện"],
    ["03/2026", "25.000", "70,0%", "717.049", "Huấn luyện"], ["04/2026", "25.000", "73,2%", "749.890", "Kiểm định (dừng sớm)"]], [1.2, 1.2, 1.8, 1.4, 1.8], { num: true }),
  H3("7.4.2. Cấu hình và quá trình huấn luyện"),
  TCAP("Bảng 7.7. Cấu hình LightGBM"),
  TABLE([["Tham số", "Giá trị"], ["Mục tiêu", "lambdarank, tối ưu NDCG@20 (truncation level 30)"], ["Tốc độ học", "0,05"], ["Số lá tối đa", "63"],
    ["Số mẫu tối thiểu mỗi lá", "100"], ["Lấy mẫu đặc trưng / dữ liệu", "0,8 / 0,8"], ["Điều chuẩn L2", "1,0"],
    ["Biến phân loại", "thể loại, nhánh, buổi, ngày trong tuần, mùa, dịp lễ"], ["Dừng sớm", "50 vòng không cải thiện trên tháng 04"]], [2.2, 4.4]),
  P("Mô hình dừng sớm ở **31 cây** với NDCG@20 = 0,746 trên tập kiểm định (tháng 04), thời gian huấn luyện 26 giây trên CPU. Việc dừng sớm cho thấy các tín hiệu chính (độ mới, độ hot, nghệ sĩ quen) được học rất nhanh; tinh chỉnh thêm (tốc độ học nhỏ hơn) có thể cải thiện thêm."),
  H3("7.4.3. Mức quan trọng đặc trưng"),
  ...FIGURE("t6_dac_trung.png", "Hình 7.5. 15 đặc trưng quan trọng nhất theo tỉ trọng gain"),
  P("Tuổi bài, độ mới và độ hot chiếm khoảng 57% tổng gain, tiếp theo là thể loại bài. Bốn đặc trưng ngữ cảnh chung (ngày trong tuần, mùa, dịp lễ, buổi) xuất hiện trong top-15; các đặc trưng ngữ cảnh cá nhân hầu như không được dùng (tổng gain khoảng 0,2%)."),
];

// ───────── CHƯƠNG 8: KẾT QUẢ ─────────
const sysOrder = ["Nghệ sĩ quen → bài mới", "3 tầng · AHP chuyên gia", "3 tầng · hiệu chỉnh", "LTR · ngữ cảnh cá nhân"];
const ttName = { "Hot 30 ngày": "Hot 30 ngày", "Nghệ sĩ quen → bài mới": "Nghệ sĩ quen → bài mới", "LightGCN động (mới → hot)": "LightGCN động (một mình)", "3 tầng · AHP chuyên gia": "Ba tầng – AHP chuyên gia", "3 tầng · hiệu chỉnh (không ngữ cảnh)": "Ba tầng – hiệu chỉnh" };
const mainRows = S2.tt_summary.filter(r => ttName[r[0]]).map(r => [ttName[r[0]], pc(r[1]), vn(r[3], 3), pc(r[4]), pc(r[5]), pc(r[6]), pc(r[7]), pc(r[8])]);
const L = ltr["LTR · ngữ cảnh cá nhân"];
mainRows.push(["**Mô hình xếp hạng ngữ cảnh**", "**" + pc(L[1]) + "**", "**" + vn(L[3], 3) + "**", "**" + pc(L[4]) + "**", "**" + pc(L[5]) + "**", pc(L[6]), "**" + pc(L[7]) + "**", pc(L[8])]);
const pairRows = [["Ba tầng – hiệu chỉnh", "vs 3 tầng · hiệu chỉnh"], ["Ba tầng – AHP chuyên gia", "vs 3 tầng · AHP chuyên gia"], ["Nghệ sĩ quen → bài mới", "vs Nghệ sĩ quen → bài mới"]].map(([n, k]) => {
  const g = gg => pairOf(k, gg); const f = r => (r[3] > 0 ? "+" : "") + vn(100 * r[3], 2);
  const ci = g("tất cả")[4].replace(/[\[\]]/g, "").split(",").map(x => (parseFloat(x) > 0 ? "+" : "") + vn(100 * parseFloat(x), 2)).join("; ");
  return [n, f(g("tất cả")) + " [" + ci + "]", f(g("mới")), f(g("ít")), f(g("đủ"))];
});
const hs = Object.fromEntries(S2.he_so.map(r => [r[0], r.slice(1)]));
const hsCols = S2.he_so_cols.slice(1);
const ch8 = [
  H1("CHƯƠNG 8. KẾT QUẢ VÀ THẢO LUẬN"),
  H2("8.1. Kết quả LightGCN (người và bài trong đồ thị)"),
  P(`Đánh giá theo người – tháng trên 6 tháng 05–10/2026 (${vn(lgs[0][9])} lượt người – tháng).`),
  TCAP("Bảng 8.1. Kết quả LightGCN trên tháng 05–10/2026"),
  TABLE([["Mô hình", "Recall@20", "KTC 95%", "NDCG@20", "HitRate@20", "Recall nghệ sĩ mới"]].concat(lgs.map((r, i) => [i === 4 ? "**LightGCN + trọng số động**" : r[0], (i === 4 ? "**" : "") + vn(r[1], 3) + (i === 4 ? "**" : ""), r[2].replace(/\./g, ","), vn(r[3], 3), vn(r[4], 3), vn(r[5], 3)])), [2.4, 1, 1.4, 1, 1, 1.3], { num: true, size: 20 }),
  ...FIGURE("h1_lightgcn.png", "Hình 8.1. Recall@20 của các mô hình trên tháng 05–10/2026", 14),
  P("LightGCN động cao hơn LightGCN thường **+5,15 điểm** (KTC 95% [+4,80; +5,51]) và cao hơn luật nghệ sĩ quen **+11,27 điểm** [+10,79; +11,75]. Luật nghệ sĩ quen gần như không gợi ý được nghệ sĩ mới (0,01%), trong khi LightGCN động đạt 9,2% – khả năng **khám phá** là giá trị riêng của lọc cộng tác. Tuy nhiên, kết quả này chỉ trên người và bài **đã có trong đồ thị** – khoảng 6–13% số cặp mới mỗi tháng."),
  H2("8.2. Kết quả toàn hệ thống trên mọi truy vấn"),
  P(`Đánh giá trên ${vn(549618)} truy vấn của 6 tháng 05–10/2026 (270.276 của người mới, 169.340 của người ít lịch sử, 110.002 của người đủ lịch sử), gồm cả người mới và bài mới.`),
  TCAP("Bảng 8.2. HitRate@20 của các hệ trên tháng 05–10/2026"),
  TABLE([["Hệ thống", "Tất cả", "NDCG@20", "Mới", "Ít", "Đủ", "Bài mới ra", "Bài cũ"]].concat(mainRows), [2.6, .9, .9, .8, .8, .8, 1, .8], { num: true, size: 20 }),
  ...FIGURE("h2_hitrate_nhanh.png", "Hình 8.2. HitRate@20 theo nhánh người nghe và theo loại bài"),
  TCAP("Bảng 8.3. Chênh lệch ghép cặp của mô hình xếp hạng ngữ cảnh so với các hệ khác (điểm %, KTC 95%)"),
  TABLE([["So với", "Tất cả [KTC 95%]", "Nhánh mới", "Nhánh ít", "Nhánh đủ"]].concat(pairRows), [2.2, 2.4, 1, 1, 1], { num: true, size: 20 }),
  P(`**Mô hình xếp hạng ngữ cảnh là hệ tốt nhất** với HitRate@20 = ${pc(L[1])} (KTC 95% ${String(L[2]).replace(/\./g, ",")}), cao hơn ba tầng – hiệu chỉnh +6,6 điểm và thắng ở cả ba nhánh. So với luật “nghệ sĩ quen → bài mới”, mô hình hơn +10,7 điểm tổng thể và +17,1 điểm ở người mới, nhưng thua nhẹ 0,9 điểm ở nhánh người nghe lâu năm – nơi quy tắc “ưu tiên tuyệt đối nghệ sĩ đã nghe” vẫn rất mạnh.`),
  P("Điểm đáng chú ý là mô hình cải thiện **đồng thời** bài mới ra (71,0% so với 66,4%) và bài cũ (18,1% so với 6,5%) – điều mà cách cộng điểm tuyến tính không làm được, vì khi tăng trọng số độ mới thì bài cũ bị đẩy xuống. Ba tầng – AHP chuyên gia vẫn khai thác **bài cũ tốt nhất (26,1%)** nhờ trọng số độ mới thấp và dựa nhiều vào gu, nghệ sĩ quen. Kết quả cho thấy rõ **đánh đổi giữa độ chính xác tổng thể và khai thác kho nhạc** – một quyết định thuộc về người vận hành, đúng tinh thần của DSS. LightGCN dùng một mình chỉ đạt 14,1% vì không gợi ý được bài mới ra (chưa có trong đồ thị)."),
  H2("8.3. Kết quả theo tháng"),
  ...FIGURE("t5_xephang_thang.png", "Hình 8.3. HitRate@20 theo tháng báo cáo"),
  TCAP("Bảng 8.4. HitRate@20 theo tháng"),
  TABLE([["Hệ thống"].concat(S.ltr_month_idx.map(m => m.slice(5) + "/" + m.slice(0, 4)))].concat(Object.entries(S.ltr_month).map(([k, v]) => [k].concat(v.map(x => vn(x, 3)))))
    .concat([["Số truy vấn"].concat(S.ltr_month_idx.map(m => vn(S.queries_month[m])))]), [2.4, 1, 1, 1, 1, 1, 1], { num: true, size: 20 }),
  P("Mô hình xếp hạng ngữ cảnh đứng đầu ở **cả 6 tháng**, với khoảng cách ổn định. Tháng 08/2026 có kết quả cao nhất của mọi hệ – tháng có nhiều bài phát hành lớn tạo ra hành vi tập trung."),
  H2("8.4. Kết quả theo phân khúc người nghe và ngữ cảnh"),
  TCAP("Bảng 8.5. HitRate@20 theo số bài người nghe đã tương tác trước mốc"),
  TABLE([["Số bài đã nghe", "Nghệ sĩ quen → bài mới", "Ba tầng – AHP", "Ba tầng – hiệu chỉnh", "Mô hình xếp hạng"]].concat(S.by_hist.map(r => [r[0]].concat(r.slice(1).map(x => vn(x, 3))))), [1.4, 1.6, 1.3, 1.5, 1.5], { num: true, size: 20 }),
  TCAP("Bảng 8.6. HitRate@20 theo buổi trong ngày và ngày trong tuần"),
  TABLE([["Ngữ cảnh truy vấn", "Nghệ sĩ quen → bài mới", "Ba tầng – AHP", "Ba tầng – hiệu chỉnh", "Mô hình xếp hạng"]].concat(S.by_daypart.concat(S.by_weekend).map(r => [r[0]].concat(r.slice(1).map(x => vn(x, 3))))), [1.4, 1.6, 1.3, 1.5, 1.5], { num: true, size: 20 }),
  P("Mô hình xếp hạng dẫn đầu ở mọi buổi trong ngày. Mức chênh với ba tầng – hiệu chỉnh lớn nhất vào **cuối tuần** (khoảng +11,6 điểm) – khớp với việc “ngày trong tuần” là đặc trưng ngữ cảnh quan trọng nhất của mô hình. Với người đã nghe nhiều (≥ 5 bài), luật nghệ sĩ quen vẫn rất cạnh tranh."),
  H2("8.5. Vai trò của ngữ cảnh"),
  P("Đóng góp của từng nhóm đặc trưng được đo bằng tỉ trọng trung bình |SHAP| trên 3.000 truy vấn của tháng 10/2026 (Hình 8.4, Bảng 8.7)."),
  ...FIGURE("h3_shap_ngucanh.png", "Hình 8.4. Hệ số hiệu dụng của từng nhóm đặc trưng ngữ cảnh (% tổng |SHAP|)", 14),
  TCAP("Bảng 8.7. Hệ số hiệu dụng (% tổng |SHAP|) theo nhánh người nghe"),
  TABLE([["Nhánh"].concat(hsCols)].concat(Object.entries(hs).map(([k, v]) => [k].concat(v.map(x => vn(x, 2))))), [1, 1, 1, 1, 1, 1, 1.2, 1.2], { num: true, size: 18 }),
  P("Nhóm nền (độ mới, độ hot, gu, nghệ sĩ quen…) chiếm khoảng 90% đóng góp. **Ngữ cảnh chung** chiếm khoảng 10%, chủ yếu là ngày trong tuần (5,3%), mùa (2,3%) và dịp lễ (2,0%); ở nhánh người mới, ngữ cảnh đóng góp nhiều hơn (khoảng 12,7%) vì thiếu tín hiệu cá nhân. **Ngữ cảnh cá nhân chỉ chiếm khoảng 0,3%**, riêng “buổi – cá nhân” bằng 0."),
  P("Kết luận: phân tích dữ liệu cho thấy ngữ cảnh cá nhân **tồn tại** (Bảng 6.5), nhưng tín hiệu này yếu so với độ mới, độ hot và nghệ sĩ quen, lại rất thưa với từng người, nên mô hình gần như không sử dụng. Lưu ý: đóng góp được đo bằng SHAP; để khẳng định định lượng “bỏ ngữ cảnh thì giảm bao nhiêu” cần thí nghiệm loại bỏ (huấn luyện lại không có nhóm đặc trưng) – đã được chuẩn bị nhưng chưa thực hiện do giới hạn thời gian."),
  H2("8.6. Lịch biên tập theo dịp lễ"),
  ...FIGURE("h4_tukhoa_dipe.png", "Hình 8.5. Mức tăng lượt nghe trong dịp của nhóm bài có từ khoá dịp lễ", 14),
  P("Ngữ cảnh thể hiện giá trị rõ rệt ở **cấp nội dung**. Nhóm bài có từ khoá của dịp được nghe trong dịp nhiều hơn hẳn ngày thường: Valentine ×15,9; Vu Lan ×9,9; Trung thu ×4,6; 30/4–1/5 ×3,2; Tết ×3,1 (nhóm lớn nhất, 920 bài); Quốc khánh ×2,8; Giáng sinh ×2,6. Đường cong lượt nghe của các bài đã có từ trước cho thấy đỉnh quanh Tết ×2,5 (2025) và ×6,1 (2026), bài Giáng sinh ×11,8 ở cả hai năm – hiệu ứng **lặp lại qua các năm**, phù hợp để lên lịch đẩy nội dung trước dịp vài ngày."),
  TCAP("Bảng 8.8. Kiểm chứng năm sau: các bài tăng mạnh năm trước có tiếp tục tăng?"),
  TABLE([["Dịp", "Năm", "Tương quan thể loại", "Số bài", "% top-20 vẫn tăng", "% nền vẫn tăng", "Chênh (điểm)"]].concat(S2.kiem_chung.map(r => [r[0], r[1], vn(r[2], 2), r[3], vn(r[4], 1), vn(r[5], 1), (r[6] > 0 ? "+" : "") + vn(r[6], 1)])), [1.8, 1.3, 1.1, .8, 1.1, 1.1, 1], { num: true, size: 18 }),
  P("Ở cấp **từng bài cũ**, bằng chứng lặp lại yếu: chỉ 5/10 dịp có tỉ lệ bài top-20 tiếp tục tăng cao hơn mức nền (+6 đến +9 điểm). Hiệu ứng mạnh nhất là **ra mắt bài mới đúng dịp** và nhóm bài theo **chủ đề** (từ khoá), không phải một bài cụ thể được nghe lại mỗi năm. Hàm ý cho người biên tập: lên lịch theo **chủ đề dịp lễ** và **phát hành bài mới** sát dịp, thay vì chỉ đẩy lại các bài cũ."),
  H2("8.7. Gợi ý hợp tác nghệ sĩ"),
  P("Sau khi loại kênh tổng hợp và kênh AI, chỉ 4,7% fan theo dõi từ hai nghệ sĩ trở lên – fan Việt Nam trên YouTube khá “trung thành một người”. Để kiểm chứng, mức trùng fan được tính **chỉ với dữ liệu trước 01/05/2026**, rồi so với 14 cặp hợp tác thật (tiêu đề có “ft.”, “feat”, “x”…) xuất hiện sau đó: mức trùng fan phân biệt được cặp hợp tác thật với **AUC 0,68** (p < 0,001); trước khi lọc kênh tổng hợp, AUC chỉ 0,54 (không có ý nghĩa)."),
  TCAP("Bảng 8.9. Ví dụ gợi ý hợp tác cho nghệ sĩ J97 (13.197 fan), xếp theo fan mới mang lại"),
  TABLE([["Hạng", "Đối tác", "Fan mới mang lại", "Tổng fan", "Lượt tương tác 12 tháng"], ["1", "MCK", "+7.952 (+60%)", "8.049", "54.204"], ["2", "Quang Hùng MasterD", "+4.844", "4.897", "67.868"], ["3", "HIEUTHUHAI", "+3.454", "3.523", "66.841"]], [.8, 2.2, 1.7, 1.2, 1.8], { num: true }),
  H2("8.8. Hệ thống demo"),
  P("Thử nghiệm trên giao diện người dùng demo: người dùng chọn Bolero, danh sách ban đầu có 16/20 bài Bolero; sau khi xem 3 bài rap, số bài rap trong top-20 tăng từ 0 lên 14 – hồ sơ người dùng được cập nhật tức thì nhờ fold-in và các đặc trưng lịch sử, không cần huấn luyện lại. Mỗi lần gợi ý mất dưới 0,1 giây. Trên trang gợi ý cho người nghe thật, với 30 người dùng mẫu tại 19h ngày 25/09/2026, mô hình xếp hạng cho 18/30 người có ít nhất một bài được đánh dấu “đã nghe sau đó”, so với 15/30 của AHP chuyên gia và 5/30 của luật nghệ sĩ quen."),
  H2("8.9. Thảo luận"),
  B("**Thời gian là ngữ cảnh mạnh nhất:** trọng số theo độ gần đây giúp LightGCN; độ mới và độ hot chiếm phần lớn đóng góp của mô hình xếp hạng. Điều này phản ánh bản chất dữ liệu bình luận – người ta bình luận khi video vừa ra."),
  B("**Học máy thắng trọng số cố định** nhờ học được tương tác phi tuyến và sở thích bài mới riêng của từng người, cải thiện cùng lúc bài mới và bài cũ."),
  B("**Ngữ cảnh cá nhân** có thật nhưng yếu trên dữ liệu comment; ngữ cảnh chung (ngày trong tuần, dịp lễ) có đóng góp nhỏ nhưng ổn định."),
  B("**Giá trị DSS:** hệ thống không chỉ đưa ra một danh sách mà cho thấy đánh đổi (chính xác ↔ khai thác kho nhạc, mở rộng ↔ an toàn) để người vận hành quyết định."),
];

// ───────── CHƯƠNG 9 ─────────
const ch9 = [
  H1("CHƯƠNG 9. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN"),
  H2("9.1. Kết luận"),
  P("Đề tài đã xây dựng một hệ hỗ trợ ra quyết định hoàn chỉnh cho nền tảng âm nhạc Việt từ dữ liệu bình luận và playlist YouTube, trả lời các câu hỏi nghiên cứu như sau:"),
  ...NL(["**LightGCN học được gu tốt hơn luật đơn giản** (+11,3 điểm Recall@20 so với nghệ sĩ quen) và **trọng số thời gian giúp thêm +5,2 điểm**; LightGCN còn có khả năng gợi ý nghệ sĩ mới mà luật không làm được.",
    "**Học máy xếp hạng tốt hơn trọng số cố định:** mô hình xếp hạng ngữ cảnh đạt HitRate@20 56,0%, hơn hệ ba tầng tốt nhất 6,6 điểm, thắng ở mọi nhánh, mọi tháng, mọi buổi.",
    "**Ngữ cảnh cá nhân tồn tại nhưng đóng góp không đáng kể** (khoảng 0,3%); ngữ cảnh chung đóng góp khoảng 10%.",
    "**Ngữ cảnh dịp lễ có giá trị rõ ở cấp nội dung:** nhóm bài đúng chủ đề được nghe gấp 2,6–15,9 lần trong dịp, phục vụ lập lịch biên tập."]),
  H2("9.2. Hạn chế"),
  B("“Nghe” được thay bằng bình luận/playlist; 72% lượt quan tâm là bài vừa phát hành, nên các chỉ số thiên về độ mới."),
  B("“Nghệ sĩ” là kênh YouTube; một số kênh là hãng đĩa hoặc chương trình tổng hợp."),
  B("Tầng ứng viên chỉ chứa 59–84% bài thật, giới hạn trần của mô hình xếp hạng; mô hình dừng sớm ở 31 cây, chưa tinh chỉnh tham số."),
  B("Đóng góp ngữ cảnh mới đo bằng SHAP, chưa có thí nghiệm loại bỏ đầy đủ; các tháng báo cáo không chứa Tết và Valentine – hai dịp có hiệu ứng mạnh."),
  B("Chi phí, cát-xê nghệ sĩ không có trong dữ liệu; phần ưu tiên thể loại khai báo cho người dùng demo là quy tắc bổ sung."),
  H2("9.3. Hướng phát triển"),
  B("**Khởi đầu lạnh cho bài mới:** vector bài mới = trung bình vector các bài cùng nghệ sĩ (và nghệ sĩ góp giọng); dùng mô hình ngôn ngữ tiếng Việt (PhoBERT) cho tiêu đề."),
  B("**Mở rộng tầng ứng viên** để nâng trần; tinh chỉnh tham số LightGBM; chạy thí nghiệm loại bỏ từng tiêu chí ngữ cảnh."),
  B("**Kết hợp chiến lược theo nhánh** (ví dụ dùng luật nghệ sĩ quen cho người nghe lâu năm); dành suất khám phá (bandit) cho bài và nghệ sĩ mới."),
  B("Bổ sung dữ liệu lượt nghe thật (nếu hợp tác được với nền tảng), dữ liệu cát-xê để mở rộng bài toán tổ chức sự kiện."),
];

const refs = [
  H1("TÀI LIỆU THAM KHẢO"),
  ...[
    "[1] X. He, K. Deng, X. Wang, Y. Li, Y. Zhang, M. Wang, “LightGCN: Simplifying and Powering Graph Convolution Network for Recommendation,” in Proc. 43rd ACM SIGIR, 2020, pp. 639–648.",
    "[2] S. Rendle, C. Freudenthaler, Z. Gantner, L. Schmidt-Thieme, “BPR: Bayesian Personalized Ranking from Implicit Feedback,” in Proc. UAI, 2009, pp. 452–461.",
    "[3] Y. Hu, Y. Koren, C. Volinsky, “Collaborative Filtering for Implicit Feedback Datasets,” in Proc. IEEE ICDM, 2008.",
    "[4] T. L. Saaty, The Analytic Hierarchy Process. New York: McGraw-Hill, 1980.",
    "[5] C. J. C. Burges, “From RankNet to LambdaRank to LambdaMART: An Overview,” Microsoft Research, Tech. Rep. MSR-TR-2010-82, 2010.",
    "[6] G. Ke et al., “LightGBM: A Highly Efficient Gradient Boosting Decision Tree,” in Advances in NeurIPS 30, 2017.",
    "[7] S. M. Lundberg, S.-I. Lee, “A Unified Approach to Interpreting Model Predictions,” in Advances in NeurIPS 30, 2017.",
    "[8] G. Adomavicius, A. Tuzhilin, “Context-Aware Recommender Systems,” in Recommender Systems Handbook, Springer, 2011, pp. 217–253.",
    "[9] F. Ricci, L. Rokach, B. Shapira (eds.), Recommender Systems Handbook, 2nd ed. Springer, 2015.",
    "[10] E. Turban, R. Sharda, D. Delen, Decision Support and Business Intelligence Systems, 9th ed. Pearson, 2011.",
    "[11] R. J. Hyndman, G. Athanasopoulos, Forecasting: Principles and Practice, 3rd ed. OTexts, 2021.",
    "[12] B. Efron, R. J. Tibshirani, An Introduction to the Bootstrap. Chapman & Hall/CRC, 1993.",
    "[13] Google, “YouTube Data API v3 – Reference,” https://developers.google.com/youtube/v3.",
  ].map(t => P(t, { noIndent: true, align: AlignmentType.LEFT })),
  H1("PHỤ LỤC. MÃ NGUỒN VÀ CÁCH CHẠY"),
  P("Mã nguồn được tổ chức thành các notebook chạy độc lập trên Colab/Kaggle (đọc dữ liệu từ Google Drive, không phụ thuộc tệp mã bên ngoài) và một ứng dụng web chạy trên máy cá nhân."),
  TCAP("Bảng P.1. Các thành phần mã nguồn"),
  TABLE([["Tệp", "Nội dung", "Môi trường"],
    ["01_eda_tien_xu_ly", "Dữ liệu mẫu, phân tích khám phá, lọc spam, gắn ngữ cảnh", "Colab (CPU)"],
    ["02_chia_du_lieu", "So sánh bảy cách chia dữ liệu, đo rò rỉ", "Colab (CPU)"],
    ["03_lightgcn_cuon_chieu", "LightGCN và LightGCN động, đánh giá cuốn chiếu", "Kaggle (GPU T4)"],
    ["04_ba_tang_ngu_canh_ahp", "Hệ ba tầng, AHP, hiệu chỉnh trọng số, chọn λ", "Kaggle (GPU T4)"],
    ["04b_mo_hinh_ngu_canh_ca_nhan", "Mô hình xếp hạng ngữ cảnh (LightGBM LambdaRank), SHAP", "Kaggle (GPU T4)"],
    ["05_lich_bien_tap_dip_le", "Mức tăng theo dịp lễ, kiểm chứng năm sau", "Colab (CPU)"],
    ["06_lineup_nghe_si", "Tập fan, trùng fan, gợi ý hợp tác, kiểm chứng hợp tác", "Colab (CPU)"],
    ["demo/web_dss", "Web DSS (FastAPI + HTML/JS); chạy bằng chay_web.bat", "Máy cá nhân"]], [2.4, 3.4, 1.4], { size: 20 }),
];

// ───────── tài liệu ─────────
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 24, color: BLACK })] })] });
const page = { size: { width: 11906, height: 16838 }, margin: { top: 1134, bottom: 1134, left: 1701, right: 1134, header: 567, footer: 567 } };
const body = [...front, ...ch1, ...ch2, ...ch3, ...ch4, ...ch5, ...ch6, ...ch7, ...ch8, ...ch9, ...refs];
const doc = new Document({
  creator: "Nhóm thực hiện", title: "Hệ hỗ trợ ra quyết định cho nền tảng âm nhạc Việt", features: { updateFields: true },
  styles: {
    default: { document: { run: { font: FONT, size: SZ, color: BLACK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 28, bold: true, color: BLACK }, paragraph: { alignment: AlignmentType.CENTER, spacing: { before: 0, after: 360 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: SZ, bold: true, color: BLACK }, paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: SZ, bold: true, italics: true, color: BLACK }, paragraph: { spacing: { before: 160, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [{ reference: "dot", levels: [{ level: 0, format: LevelFormat.BULLET, text: "–", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 720, hanging: 360 } }, run: { font: FONT, color: BLACK } } }] }]
    .concat(NUMS.map(ref => ({ reference: ref, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1)", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 720, hanging: 360 } }, run: { font: FONT, color: BLACK } } }] }))) },
  sections: [{ properties: { page }, children: cover },
    { properties: { page, type: SectionType.NEXT_PAGE, pageNumbers: { start: 1 } }, footers: { default: footer }, children: body }],
});
const out = process.argv[2] || path.join(__dirname, "BaoCao_DSS_AmNhac.docx");
Packer.toBuffer(doc).then(buf => { fs.writeFileSync(out, buf); console.log("ok", out, buf.length); });

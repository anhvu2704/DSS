// Slide thuyết trình — DSS âm nhạc Việt (16:9, structured deck)
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const RDS = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const SKILL = "C:\\Users\\VuLe\\.claude\\skills\\synced\\8ed09375-f4b3-4aaa-a7d5-02d7f7dd425d_226c9a69-6e9e-44e7-b99e-0204c41d6d43\\pptx";
const { applyTheme } = require(path.join(SKILL, "scripts", "apply_theme.js"));

const THEME = { name: "Melodia", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "1B1530", lt1: "FFFFFF", dk2: "2D1B4E", lt2: "F4F1FA", accent1: "6C3FC5", accent2: "F2545B", accent3: "F5A524",
    accent4: "2BB6A3", accent5: "9B8BC0", accent6: "D6CCEB", hlink: "6C3FC5", folHlink: "9B8BC0" } };
const H = { plum: "2D1B4E", violet: "6C3FC5", coral: "F2545B", amber: "F5A524", teal: "2BB6A3", mist: "F4F1FA", lav: "D6CCEB", gray: "6B6680", ink: "1B1530" };

async function icon(Comp, color, size = 256) {
  const svg = RDS.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.title = "Hệ hỗ trợ ra quyết định cho nền tảng âm nhạc Việt";
  const C = pres.SchemeColor;

  pres.defineSlideMaster({ title: "DARK_TITLE", background: { color: H.plum },
    objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.55, w: 8.8, h: 1.5, fontSize: 36, bold: true, color: C.background1, valign: "bottom" }, text: "" } },
              { placeholder: { options: { name: "body", type: "body", x: 0.6, y: 3.15, w: 8.8, h: 1.2, fontSize: 16, color: C.accent6, valign: "top" }, text: "" } }] });
  pres.defineSlideMaster({ title: "CONTENT", background: { color: "FFFFFF" },
    objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.5, y: 0.3, w: 9.0, h: 0.75, fontSize: 26, bold: true, color: C.text2, valign: "middle", align: "left", margin: 0 }, text: "" } }],
    slideNumber: { x: 9.2, y: 5.25, w: 0.5, h: 0.25, fontSize: 10, color: "9B8BC0", align: "right" } });

  const NOTE = (s, t) => s.addNotes(t);
  const T = (s, text, o) => s.addText(text, { isTextBox: true, fontFace: "Calibri", color: H.ink, fontSize: 14, margin: 0, ...o });
  const card = (s, x, y, w, h, fill = H.mist) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill }, rectRadius: 0.12 });
  const circleIcon = async (s, Comp, x, y, d, bg, fg = "FFFFFF") => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: bg }, line: { color: bg } });
    s.addImage({ data: await icon(Comp, fg), x: x + d * 0.24, y: y + d * 0.24, w: d * 0.52, h: d * 0.52 });
  };
  const chartBase = { catAxisLabelColor: H.gray, valAxisLabelColor: H.gray, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
    dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", catAxisLabelFontSize: 11, valAxisLabelFontSize: 10, dataLabelFontSize: 10,
    valGridLine: { color: "E6E1F0", size: 0.5 }, catGridLine: { style: "none" }, dataLabelColor: H.ink };
  const fs = require("fs");
  // ảnh vừa khung (x, y, w, h), giữ tỉ lệ, căn giữa
  const pic = (s, file, x, y, w, h, alt) => {
    const b = fs.readFileSync(path.join(__dirname, "fig", file)); const iw = b.readUInt32BE(16), ih = b.readUInt32BE(20);
    let ww = w, hh = w * ih / iw; if (hh > h) { hh = h; ww = h * iw / ih; }
    s.addImage({ path: path.join(__dirname, "fig", file), x: x + (w - ww) / 2, y: y + (h - hh) / 2, w: ww, h: hh, altText: alt || file });
  };
  // slide: ảnh trái + thẻ ghi chú phải
  const figSlide = (section, title, file, alt, bullets, note, big) => {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
    s.addText(title, { placeholder: "title" });
    pic(s, file, 0.4, 1.2, 6.35, 3.85, alt);
    card(s, 6.95, 1.3, 2.6, 3.65, H.mist);
    const runs = [];
    if (big) runs.push({ text: big[0], options: { fontFace: "Cambria", fontSize: 30, bold: true, color: H.coral, breakLine: true } },
      { text: big[1], options: { fontSize: 12, color: H.gray, breakLine: true } }, { text: " ", options: { fontSize: 6, breakLine: true } });
    bullets.forEach((t, i) => runs.push({ text: t, options: { bullet: true, breakLine: i < bullets.length - 1 } }));
    T(s, runs, { x: 7.1, y: 1.45, w: 2.3, h: 3.4, fontSize: 12, valign: "top", paraSpaceAfter: 5 });
    if (note) NOTE(s, note);
    return s;
  };

  // 1 ── Tiêu đề
  pres.addSection({ title: "Mở đầu" });
  let s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Mở đầu" });
  s.addText("Hệ hỗ trợ ra quyết định cho nền tảng âm nhạc Việt", { placeholder: "title" });
  s.addText("Từ dữ liệu bình luận và playlist YouTube · Gợi ý theo ngữ cảnh · Lịch biên tập · Hợp tác nghệ sĩ", { placeholder: "body" });
  s.addImage({ data: await icon(fa.FaMusic, H.coral), x: 0.6, y: 0.7, w: 0.7, h: 0.7 });
  T(s, "Báo cáo môn học · [Tên sinh viên – MSSV] · GVHD: [Tên giảng viên]", { x: 0.6, y: 4.75, w: 8.8, h: 0.35, fontSize: 12, color: H.lav });
  NOTE(s, "Giới thiệu đề tài: xây dựng một hệ hỗ trợ ra quyết định cho âm nhạc Việt từ dữ liệu YouTube công khai, phục vụ ba nhóm quyết định.");

  // 2 ── Bài toán
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mở đầu" });
  s.addText("Ba quyết định mà hệ thống hỗ trợ", { placeholder: "title" });
  const probs = [[fa.FaHeadphones, H.violet, "Gợi ý bài hát", "Người nghe nên nghe gì tiếp, vào lúc này, kể cả khi là người mới?"],
    [fa.FaCalendarAlt, H.coral, "Lịch biên tập", "Sắp đến dịp lễ: nên đẩy bài nào, chủ đề nào, trước bao lâu?"],
    [fa.FaHandshake, H.teal, "Hợp tác nghệ sĩ", "Nghệ sĩ A nên feat với ai để tiếp cận nhiều khán giả mới nhất?"]];
  for (let i = 0; i < 3; i++) {
    const x = 0.5 + i * 3.08;
    card(s, x, 1.35, 2.85, 3.2);
    await circleIcon(s, probs[i][0], x + 0.3, 1.6, 0.75, probs[i][1]);
    T(s, probs[i][2], { x: x + 0.3, y: 2.55, w: 2.3, h: 0.45, fontFace: "Cambria", fontSize: 18, bold: true, color: H.plum });
    T(s, probs[i][3], { x: x + 0.3, y: 3.05, w: 2.3, h: 1.3, fontSize: 14, valign: "top" });
  }
  T(s, "Dữ liệu là bình luận và playlist công khai — tín hiệu quan tâm chủ động của người nghe", { x: 0.5, y: 4.75, w: 9, h: 0.35, fontSize: 12, italic: true, color: H.gray });
  NOTE(s, "Hệ hỗ trợ ra quyết định khác hệ tự động: đưa phương án kèm lý do và cho người vận hành thử giả định khác (what-if).");

  // 3 ── Dữ liệu
  pres.addSection({ title: "Dữ liệu và phương pháp" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Dữ liệu và phương pháp" });
  s.addText("3,78 triệu tương tác của 909 nghìn người nghe", { placeholder: "title" });
  const stats = [["3,78 tr", "sự kiện (comment + playlist)"], ["909 N", "người nghe"], ["15.630", "bài hát"], ["133", "kênh âm nhạc"]];
  stats.forEach(([v, l], i) => {
    const x = 0.5 + i * 2.27;
    card(s, x, 1.3, 2.05, 1.55);
    T(s, v, { x: x + 0.15, y: 1.42, w: 1.75, h: 0.75, fontFace: "Cambria", fontSize: 34, bold: true, color: i % 2 ? H.coral : H.violet });
    T(s, l, { x: x + 0.15, y: 2.2, w: 1.75, h: 0.5, fontSize: 13, color: H.gray });
  });
  T(s, [{ text: "11/2024 – 10/2026 · ", options: { bold: true } }, { text: "lọc spam 8 luật (link, sao chép, bot dồn dập, tài khoản bất thường…) giữ lại ~97–98% bình luận thật", options: {} }],
    { x: 0.5, y: 3.15, w: 9, h: 0.45, fontSize: 15 });
  T(s, [{ text: "Đặc điểm quan trọng: ", options: { bold: true, color: H.coral } },
    { text: "dữ liệu rất thưa và mang tính fandom — 72% lượt quan tâm mới là bài vừa phát hành; chỉ 4,7% fan theo dõi từ 2 nghệ sĩ trở lên", options: {} }],
    { x: 0.5, y: 3.7, w: 9, h: 0.7, fontSize: 15, valign: "top" });
  T(s, "Mỗi sự kiện gắn ngữ cảnh: buổi · ngày thường/cuối tuần · mùa · dịp lễ (Tết, Trung thu, Vu Lan, 30/4, 2/9…)", { x: 0.5, y: 4.55, w: 9, h: 0.4, fontSize: 13, color: H.gray });
  NOTE(s, "Luật bot dồn dập ban đầu loại nhầm 17% bình luận vì fan bình luận dồn trên cùng MV; sửa thành đếm số video khác nhau.");

  // 3a–3e ── EDA (ảnh)
  const SD = "Dữ liệu và phương pháp";
  figSlide(SD, "Làm sạch: 8 luật lọc spam", "e7_spam.png", "Số bình luận bị loại theo từng luật",
    ["Ngoài khoảng thời gian: 54.779", "Link, SĐT, quảng cáo: 14.604", "Sao chép hàng loạt: 8.578", "Bot dồn dập: 6.437", "Chủ kênh tự bình luận: 4.380"],
    "Luật bot ban đầu đếm số bình luận trong 10 phút, loại nhầm 17%; sửa thành đếm số video khác nhau còn 0,17%.", ["97,6%", "bình luận được giữ lại"]);
  figSlide(SD, "Dữ liệu rất thưa và có đuôi dài", "e2_phan_bo.png", "Phân bố số bài mỗi người và số người mỗi bài, thang log",
    ["69,5% người nghe chỉ có 1 bài", "Chỉ 2% (18.344 người) có ≥ 10 bài", "1% bài hot nhất chiếm 46,6% tương tác", "Mật độ ma trận 0,0125%"],
    "Hai phân bố gần thẳng trên thang log–log: dạng luỹ thừa. Hệ quả: bắt buộc xử lý người dùng mới và chống thiên lệch về bài quá phổ biến.", ["1,95", "bài trung bình mỗi người"]);
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: SD });
  s.addText("Hoạt động bị chi phối bởi sự kiện phát hành", { placeholder: "title" });
  pic(s, "e1_theo_thang.png", 0.5, 1.15, 9.0, 3.3, "Số sự kiện theo tháng");
  T(s, [{ text: "Đỉnh 06/2025: 368.474 sự kiện · thấp nhất 05/2026: 69.960. ", options: { bold: true, color: H.plum } },
    { text: "Các đỉnh trùng với MV lớn và chương trình âm nhạc truyền hình; playlist chỉ chiếm 1,3% sự kiện.", options: { color: H.gray } }],
    { x: 0.5, y: 4.55, w: 9, h: 0.55, fontSize: 13, valign: "top" });
  NOTE(s, "Biến động mạnh theo tháng → đánh giá phải theo từng tháng, có khoảng tin cậy, không gộp một tập test duy nhất.");
  figSlide(SD, "Người nghe bình luận ngay khi bài vừa ra", "e6_tuoi_bai.png", "Tuổi bài khi người nghe tương tác lần đầu",
    ["70,4% trong vòng 7 ngày", "80,5% trong vòng 30 ngày", "Chỉ 7,3% cho bài trên 1 năm", "→ Độ mới phải tính đúng tại thời điểm gợi ý"],
    "Phát hiện quan trọng nhất của EDA: hành vi mang tính fandom, theo dõi nghệ sĩ và phản hồi ngay khi có sản phẩm mới.", ["47,2%", "tương tác trong 1 ngày đầu"]);
  figSlide(SD, "Buổi tối và Chủ nhật sôi động nhất", "e3_buoi_thu.png", "Tỉ lệ sự kiện theo thứ và buổi",
    ["Tối 29,9% · khuya 18,8%", "Sáng 17,8% · chiều 17,0% · trưa 16,5%", "Cuối tuần 31,5% (kỳ vọng 28,6%)", "Dịp lễ chiếm 5,8% sự kiện"],
    "Ngữ cảnh thời gian có biến động rõ → đáng kiểm tra vai trò trong gợi ý.", ["5,0%", "ô cao nhất: tối Chủ nhật"]);
  figSlide(SD, "V-Pop áp đảo lượt tương tác", "e4_the_loai.png", "Tỉ lệ số bài và tỉ lệ sự kiện theo thể loại",
    ["V-Pop: 29,5% số bài nhưng 77,8% sự kiện", "Bolero: 24% số bài, chỉ 2,6% sự kiện", "13 nhóm thể loại suy từ tiêu đề và kênh"],
    "Mất cân đối thể loại khiến đặc trưng thể loại ít phân biệt giữa các bài phổ biến.", null);

  // 4 ── Kiến trúc
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Dữ liệu và phương pháp" });
  s.addText("Kiến trúc hệ thống", { placeholder: "title" });
  s.addImage({ path: path.join(__dirname, "fig", "h5_kientruc.png"), x: 0.5, y: 1.35, w: 9.0, h: 9.0 * 0.355, altText: "Sơ đồ kiến trúc hệ thống" });
  T(s, "Lõi là gợi ý bài hát hai tầng: LightGCN học gu → tầng ứng viên → mô hình xếp hạng LightGBM", { x: 0.5, y: 4.7, w: 9, h: 0.4, fontSize: 14, color: H.gray });
  NOTE(s, "Ba phân hệ dùng chung dữ liệu; tất cả đưa lên một web DSS có what-if và mô phỏng người dùng thời gian thực.");

  // 5 ── Đánh giá
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Dữ liệu và phương pháp" });
  s.addText("Đánh giá cuốn chiếu: không nhìn trộm tương lai", { placeholder: "title" });
  const steps = [["1", "Cắt theo tháng", "Kiểm tra tháng 8 → mô hình chỉ học dữ liệu trước 01/08"], ["2", "Tạo truy vấn", "Mỗi lần người nghe chạm một bài lần đầu = 1 truy vấn, đúng thời điểm"],
    ["3", "Gợi ý & chấm", "Bài thật nằm trong top-20 → trúng (HitRate@20)"], ["4", "Kiểm định", "Bootstrap theo người, so ghép cặp trên cùng truy vấn"]];
  steps.forEach(([n, t, d], i) => {
    const x = 0.5 + i * 2.3;
    s.addShape(pres.shapes.OVAL, { x: x, y: 1.4, w: 0.6, h: 0.6, fill: { color: H.violet }, line: { color: H.violet } });
    T(s, n, { x: x, y: 1.4, w: 0.6, h: 0.6, align: "center", valign: "middle", bold: true, color: "FFFFFF", fontSize: 18 });
    if (i < 3) s.addShape(pres.shapes.LINE, { x: x + 0.7, y: 1.7, w: 1.5, h: 0, line: { color: H.lav, width: 2, endArrowType: "triangle" } });
    T(s, t, { x: x, y: 2.15, w: 2.1, h: 0.4, fontFace: "Cambria", bold: true, fontSize: 16, color: H.plum });
    T(s, d, { x: x, y: 2.6, w: 2.05, h: 1.2, fontSize: 13, valign: "top" });
  });
  card(s, 0.5, 3.95, 9, 0.85, H.mist);
  T(s, [{ text: "Chỉnh tham số: 01–04/2026   ·   Báo cáo: 05–10/2026", options: { bold: true, color: H.plum } }, { text: "   (549.618 truy vấn; chia ngẫu nhiên cho kết quả cao giả tạo do rò rỉ)", options: { color: H.gray } }],
    { x: 0.75, y: 4.1, w: 8.5, h: 0.55, fontSize: 14, valign: "middle" });
  NOTE(s, "Đã so 7 cách chia dữ liệu; chọn cuốn chiếu vì phản ánh đúng tình huống thật: hệ thống chỉ biết quá khứ.");

  // 6 ── LightGCN
  pres.addSection({ title: "Mô hình và kết quả" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mô hình và kết quả" });
  s.addText("LightGCN có trọng số thời gian học gu tốt nhất", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{ name: "Recall@20", labels: ["Phổ biến", "Hot 30 ngày", "Nghệ sĩ quen", "LightGCN", "LightGCN + trọng số động"], values: [0.029, 0.277, 0.318, 0.379, 0.430] }],
    { x: 0.5, y: 1.2, w: 5.8, h: 3.9, barDir: "bar", ...chartBase, chartColors: [H.lav, H.lav, H.lav, H.violet, H.coral], showLegend: false,
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000", valAxisMaxVal: 0.5, valAxisLabelFormatCode: "0.0",
      showTitle: true, title: "Recall@20 · tháng 05–10/2026", titleFontFace: "+mn-lt", titleFontSize: 12, titleColor: H.gray });
  card(s, 6.6, 1.3, 2.9, 1.55, H.mist);
  T(s, "+5,2 điểm %", { x: 6.8, y: 1.4, w: 2.6, h: 0.7, fontFace: "Cambria", fontSize: 32, bold: true, color: H.coral });
  T(s, "so với LightGCN thường (KTC 95% [+4,8; +5,5]), thắng 10/10 tháng", { x: 6.8, y: 2.1, w: 2.6, h: 0.7, fontSize: 13 });
  T(s, [{ text: "Trọng số động: ", options: { bold: true } }, { text: "tương tác càng gần đây càng nặng (chu kỳ bán rã 60 ngày) — thời gian là ngữ cảnh mạnh nhất", options: {} }],
    { x: 6.6, y: 3.1, w: 2.9, h: 1.4, fontSize: 13, valign: "top" });
  NOTE(s, "LightGCN học trên đồ thị người–bài; luật nghệ sĩ quen gần như không gợi ý được nghệ sĩ mới (0%), LightGCN động đạt 9,2%.");

  const SM = "Mô hình và kết quả";
  figSlide(SM, "Huấn luyện LightGCN: chọn half-life và epoch", "t1_lightgcn_epoch.png", "Recall@20 theo epoch và half-life",
    ["Chỉnh trên tháng 01–04/2026", "Half-life 60 ngày tốt nhất ở mọi epoch, đỉnh ở epoch 30", "Không suy giảm: 0,322 ở epoch 60", "GPU T4: 13–18 phút mỗi lần, tổng ~8,7 giờ"],
    "Mỗi tháng huấn luyện lại từ đầu chỉ với dữ liệu trước tháng đó. 64 chiều, 3 lớp, Adam 1e-3, BPR.", ["0,355", "Recall@20 (half-life 60, epoch 30)"]);
  figSlide(SM, "LightGCN động thắng cả 10/10 tháng", "t2_lightgcn_thang.png", "Recall@20 theo tháng",
    ["Vùng tô: tháng chỉnh tham số", "Mức tăng lớn nhất tháng 07–08: +6,2 và +8,5 điểm", "Gu thay đổi nhanh → trọng số thời gian phát huy"],
    "Kết quả chỉ trên người và bài đã có trong đồ thị (6–13% cặp mới mỗi tháng); toàn hệ thống đánh giá trên mọi truy vấn.", ["10/10", "tháng vượt LightGCN thường"]);

  // 7 ── Hệ ba tầng
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mô hình và kết quả" });
  s.addText("Hệ ba tầng: 6 tiêu chí, hai nguồn trọng số", { placeholder: "title" });
  const crit = [["CF · giống gu", H.violet], ["Nghệ sĩ quen", H.coral], ["Bài mới của nghệ sĩ quen", "C2185B"], ["Độ mới", H.teal], ["Độ hot", H.amber], ["Hợp ngữ cảnh", "8E5CD9"]];
  crit.forEach(([t, c], i) => {
    const x = 0.5 + (i % 3) * 1.55, y = 1.35 + Math.floor(i / 3) * 1.0;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 1.42, h: 0.82, fill: { color: c }, line: { color: c }, rectRadius: 0.1 });
    T(s, t, { x: x + 0.08, y, w: 1.26, h: 0.82, fontSize: 13, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  });
  T(s, "Người nghe chia 3 nhánh: mới (0 bài) · ít (1–4) · đủ (≥ 5); giới hạn 3 bài / nghệ sĩ", { x: 0.5, y: 3.45, w: 4.6, h: 0.65, fontSize: 13, color: H.gray, valign: "top" });
  card(s, 5.4, 1.35, 4.1, 1.5); card(s, 5.4, 3.0, 4.1, 1.5);
  T(s, "AHP chuyên gia", { x: 5.6, y: 1.45, w: 3.7, h: 0.4, fontFace: "Cambria", bold: true, fontSize: 16, color: H.plum });
  T(s, "So sánh từng cặp tiêu chí (CR < 0,1). Độ mới nặng 8% → khai thác kho nhạc cũ tốt: 26,1% bài cũ trúng", { x: 5.6, y: 1.85, w: 3.7, h: 0.95, fontSize: 13, valign: "top" });
  T(s, "Hiệu chỉnh từ dữ liệu", { x: 5.6, y: 3.1, w: 3.7, h: 0.4, fontFace: "Cambria", bold: true, fontSize: 16, color: H.plum });
  T(s, "Thử 157 bộ trọng số trên 01–04: độ mới chiếm 67–92% → chính xác hơn (49,4%) nhưng chỉ đẩy bài mới", { x: 5.6, y: 3.5, w: 3.7, h: 0.95, fontSize: 13, valign: "top" });
  T(s, "→ Đánh đổi chính xác ↔ khai thác kho nhạc: quyết định của người vận hành", { x: 0.5, y: 4.75, w: 9, h: 0.4, fontSize: 14, bold: true, color: H.coral });
  NOTE(s, "Bài mới của nghệ sĩ quen = đã từng nghe nghệ sĩ × độ mới — đúng hành vi fandom. Ngữ cảnh: λ* = 0 sau khi tính đúng độ mới.");

  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: SM });
  s.addText("Hiệu chỉnh 157 bộ trọng số và chọn λ", { placeholder: "title" });
  pic(s, "t3_hieu_chinh.png", 0.35, 1.15, 4.6, 2.6, "HitRate@20 của 157 bộ trọng số theo nhánh");
  pic(s, "t4_lambda.png", 5.05, 1.15, 4.6, 2.6, "HitRate@20 theo hệ số ngữ cảnh lambda");
  T(s, "◆ AHP chuyên gia   ★ bộ được chọn", { x: 0.35, y: 3.75, w: 4.6, h: 0.3, fontSize: 11, color: H.gray, align: "center" });
  T(s, "Tăng λ làm HitRate giảm ở cả 3 nhánh → λ* = 0", { x: 5.05, y: 3.75, w: 4.6, h: 0.3, fontSize: 11, color: H.gray, align: "center" });
  card(s, 0.5, 4.15, 9, 0.85, H.mist);
  T(s, [{ text: "AHP → bộ tốt nhất (tháng 01–04): ", options: { bold: true, color: H.plum } },
    { text: "mới 0,305 → 0,460 · ít 0,413 → 0,626 · đủ 0,521 → 0,627. Bộ được chọn dồn 67–92% trọng số cho độ mới.", options: {} }],
    { x: 0.7, y: 4.2, w: 8.6, h: 0.75, fontSize: 13, valign: "middle" });
  NOTE(s, "Mẫu 20.000 truy vấn mỗi tháng, xếp hạng y hệt lúc báo cáo (top-100, 3 bài/nghệ sĩ, top-20). 150 bộ ngẫu nhiên theo Dirichlet + bộ chuyên gia + 6 bộ mẫu.");

  // 8 ── Ngữ cảnh cá nhân — phát hiện dữ liệu
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mô hình và kết quả" });
  s.addText("Ngữ cảnh cá nhân: có trong dữ liệu, nhưng yếu", { placeholder: "title" });
  const fnd = [["×2,3", "mỗi người có giờ nghe riêng (so với ngẫu nhiên)", H.violet], ["+19–24%", "cùng người, buổi khác nghe nghệ sĩ khác", H.coral],
    ["0,59", "“thích bài mới” ổn định theo từng người", H.teal], ["0,11", "dịp lễ gần như không mang tính cá nhân", H.gray]];
  fnd.forEach(([v, l, c], i) => {
    const x = 0.5 + (i % 2) * 4.6, y = 1.3 + Math.floor(i / 2) * 1.55;
    card(s, x, y, 4.4, 1.35);
    T(s, v, { x: x + 0.25, y: y + 0.15, w: 2.1, h: 1.05, fontFace: "Cambria", fontSize: 30, bold: true, color: c, valign: "middle" });
    T(s, l, { x: x + 2.4, y: y + 0.15, w: 1.85, h: 1.05, fontSize: 14, valign: "middle" });
  });
  T(s, "Phân tích 18 nghìn người nghe có ≥ 10 bài, so với hoán vị ngẫu nhiên → thiết kế đặc trưng cho mô hình xếp hạng", { x: 0.5, y: 4.55, w: 9, h: 0.5, fontSize: 13, color: H.gray });
  NOTE(s, "Đoán thô theo thể loại hay nghe ở buổi này còn kém hơn đoán theo thể loại chung (0,75 so với 0,81) → bắt buộc làm mượt về mức chung của chính người đó.");

  // 9 ── Mô hình xếp hạng
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mô hình và kết quả" });
  s.addText("LightGBM xếp hạng: mỗi người một cách kết hợp", { placeholder: "title" });
  const flow = [[fa.FaProjectDiagram, "LightGCN", "Điểm gu (CF) — train riêng trên đồ thị"], [fa.FaFilter, "Ứng viên", "Top-60 × 3 cách chấm → 100–180 bài"],
    [fa.FaLayerGroup, "31 đặc trưng", "Nền · ngữ cảnh chung · ngữ cảnh cá nhân"], [fa.FaSortAmountDown, "LambdaRank", "Học từ 01–03, chọn số cây trên 04"]];
  for (let i = 0; i < 4; i++) {
    const x = 0.5 + i * 2.3;
    await circleIcon(s, flow[i][0], x + 0.55, 1.35, 0.8, [H.violet, H.coral, H.teal, H.amber][i]);
    T(s, flow[i][1], { x, y: 2.3, w: 1.9, h: 0.4, align: "center", fontFace: "Cambria", bold: true, fontSize: 16, color: H.plum });
    T(s, flow[i][2], { x, y: 2.7, w: 1.9, h: 0.75, align: "center", fontSize: 13, valign: "top" });
    if (i < 3) s.addShape(pres.shapes.LINE, { x: x + 1.5, y: 1.75, w: 0.75, h: 0, line: { color: H.lav, width: 2, endArrowType: "triangle" } });
  }
  card(s, 0.5, 3.7, 9, 1.15, H.mist);
  T(s, [{ text: "Ngữ cảnh vào mô hình 3 dạng: ", options: { bold: true, color: H.plum } },
    { text: "① ngữ cảnh thô (buổi, ngày, mùa, dịp lễ — biến phân loại) · ② bài này được mọi người nghe nhiều trong ngữ cảnh này · ③ chính người này nghe thể loại/nghệ sĩ đó vào buổi này nhiều hơn mức thường của họ", options: {} }],
    { x: 0.75, y: 3.8, w: 8.5, h: 0.95, fontSize: 13, valign: "middle" });
  NOTE(s, "CF và ngữ cảnh tách hai tầng: dữ liệu ngữ cảnh mỗi người rất thưa, đưa vào đồ thị sẽ làm loãng tín hiệu CF. Cây quyết định tự học tương tác phi tuyến.");

  figSlide(SM, "Huấn luyện LightGBM LambdaRank", "t6_dac_trung.png", "15 đặc trưng quan trọng nhất theo gain",
    ["4 × 25.000 truy vấn, ~2,9 triệu dòng", "Train 01–03, dừng sớm trên 04", "Nhãn 1 = bài thật, 0 = 40 ứng viên khác", "Dừng ở 31 cây, 26 giây CPU", "Tuổi bài, độ mới, độ hot ≈ 57% gain; cam = ngữ cảnh"],
    "Tham số: learning rate 0,05; 63 lá; min 100 mẫu/lá; lấy mẫu 0,8; L2 = 1. Biến phân loại: thể loại, nhánh, buổi, ngày, mùa, dịp lễ. Bài thật nằm trong ứng viên ở 70–73% truy vấn.", ["0,746", "NDCG@20 tập kiểm định"]);

  // 10 ── Kết quả chính
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mô hình và kết quả" });
  s.addText("Mô hình xếp hạng đạt 56,0% — tốt nhất", { placeholder: "title" });
  const lab = ["Người mới", "Ít lịch sử", "Đủ lịch sử", "Bài mới ra", "Bài cũ"];
  s.addChart(pres.charts.BAR, [
    { name: "Nghệ sĩ quen → bài mới", labels: lab, values: [0.320, 0.534, 0.655, 0.604, 0.070] },
    { name: "AHP chuyên gia", labels: lab, values: [0.297, 0.476, 0.565, 0.463, 0.261] },
    { name: "Hiệu chỉnh", labels: lab, values: [0.421, 0.555, 0.582, 0.664, 0.065] },
    { name: "Mô hình xếp hạng", labels: lab, values: [0.491, 0.614, 0.645, 0.710, 0.181] }],
    { x: 0.4, y: 1.15, w: 6.2, h: 4.0, barDir: "col", barGrouping: "clustered", ...chartBase, chartColors: [H.lav, "9B8BC0", H.plum, H.coral],
      showLegend: true, legendPos: "b", legendFontSize: 10, valAxisLabelFormatCode: "0%", valAxisMaxVal: 0.8 });
  card(s, 6.85, 1.25, 2.65, 1.5, H.mist);
  T(s, "56,0%", { x: 7.0, y: 1.32, w: 2.4, h: 0.75, fontFace: "Cambria", fontSize: 36, bold: true, color: H.coral });
  T(s, "HitRate@20 tổng thể (549.618 truy vấn)", { x: 7.0, y: 2.05, w: 2.4, h: 0.6, fontSize: 12 });
  T(s, [{ text: "+6,6 điểm %", options: { bold: true, color: H.plum } }, { text: " so với hệ cũ tốt nhất, thắng cả 3 nhánh", options: { breakLine: true } },
    { text: "+15,4 điểm %", options: { bold: true, color: H.plum } }, { text: " so với AHP chuyên gia", options: { breakLine: true } },
    { text: "Bài cũ: 18% ", options: { bold: true, color: H.plum } }, { text: "(hiệu chỉnh chỉ 6,5%)", options: {} }],
    { x: 6.85, y: 2.95, w: 2.65, h: 1.9, fontSize: 13, valign: "top", paraSpaceAfter: 6 });
  NOTE(s, "Tất cả chênh lệch có ý nghĩa thống kê. Chỉ thua luật nghệ sĩ quen 0,9 điểm % ở nhánh người nghe lâu năm. AHP chuyên gia vẫn mạnh nhất với bài cũ (26%).");

  figSlide(SM, "Dẫn đầu ổn định qua cả 6 tháng", "t5_xephang_thang.png", "HitRate@20 theo tháng báo cáo",
    ["Đứng đầu 6/6 tháng 05–10/2026", "Tháng 08: cao nhất mọi hệ (nhiều bài lớn ra mắt)", "Cuối tuần: +11,6 điểm so với hiệu chỉnh", "Dẫn đầu ở mọi buổi trong ngày"],
    "Số truy vấn mỗi tháng từ 36.183 (05) đến 137.340 (09).", ["6/6", "tháng đứng đầu"]);

  // 11 ── Ngữ cảnh đóng góp bao nhiêu
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mô hình và kết quả" });
  s.addText("Ngữ cảnh góp ~10%, chủ yếu là ngữ cảnh chung", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{ name: "% |SHAP|", labels: ["Ngày trong tuần · chung", "Mùa", "Dịp lễ", "Buổi · chung", "Ngày trong tuần · cá nhân", "Buổi · cá nhân"], values: [5.29, 2.31, 2.01, 0.58, 0.31, 0.0] }],
    { x: 0.4, y: 1.2, w: 5.6, h: 3.8, barDir: "bar", ...chartBase, chartColors: [H.violet], showLegend: false, showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "0.0\"%\"", valAxisMaxVal: 7, showTitle: true, title: "Đóng góp vào điểm mô hình (% tổng |SHAP|)", titleFontFace: "+mn-lt", titleFontSize: 12, titleColor: H.gray });
  card(s, 6.3, 1.3, 3.2, 3.5, H.mist);
  T(s, [{ text: "89,5%", options: { fontFace: "Cambria", fontSize: 30, bold: true, color: H.plum, breakLine: true } },
    { text: "là tín hiệu nền: độ mới, độ hot, gu, nghệ sĩ quen", options: { fontSize: 13, breakLine: true } },
    { text: " ", options: { fontSize: 8, breakLine: true } },
    { text: "~0,3%", options: { fontFace: "Cambria", fontSize: 30, bold: true, color: H.coral, breakLine: true } },
    { text: "là ngữ cảnh cá nhân — tồn tại trong dữ liệu nhưng mô hình gần như không dùng", options: { fontSize: 13 } }],
    { x: 6.5, y: 1.45, w: 2.85, h: 3.2, valign: "top" });
  NOTE(s, "Giá trị thật của ngữ cảnh nằm ở cấp nội dung (lịch biên tập), không phải xếp hạng cá nhân trên dữ liệu comment. Lưu ý: đo bằng SHAP, chưa phải thí nghiệm loại bỏ.");

  // 12 ── Lịch biên tập
  pres.addSection({ title: "Ứng dụng DSS" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Ứng dụng DSS" });
  s.addText("Bài đúng chủ đề dịp lễ được nghe gấp nhiều lần", { placeholder: "title" });
  const kwl = ["Valentine", "Vu Lan", "Trung thu", "30/4–1/5", "Tết Nguyên đán", "Quốc khánh", "Giáng sinh"], kwv = [15.94, 9.86, 4.58, 3.18, 3.12, 2.81, 2.58];
  s.addChart(pres.charts.BAR, [{ name: "×", labels: kwl, values: kwv }],
    { x: 0.4, y: 1.2, w: 5.6, h: 3.8, barDir: "bar", ...chartBase, chartColors: [H.coral], showLegend: false, showValue: true, dataLabelPosition: "outEnd",
      dataLabelFormatCode: "\"×\"0.0", valAxisMaxVal: 18, showTitle: true, title: "Lượt nghe trong dịp so với ngày thường (bài có từ khoá của dịp)", titleFontFace: "+mn-lt", titleFontSize: 12, titleColor: H.gray });
  await circleIcon(s, fa.FaCalendarCheck, 6.35, 1.35, 0.7, H.coral);
  T(s, "Tết: 920 bài có chữ Tết/Xuân, nghe gấp ×3,1 trong dịp", { x: 7.2, y: 1.35, w: 2.3, h: 0.75, fontSize: 14, bold: true, color: H.plum, valign: "middle" });
  T(s, [{ text: "Đường cong quanh ngày lễ: bài Tết cũ tăng ×2,5 (2025) và ×6,1 (2026); bài Giáng sinh ×11,8 cả hai năm", options: { breakLine: true } },
    { text: " ", options: { fontSize: 6, breakLine: true } },
    { text: "→ Lên lịch đẩy nội dung chủ đề dịp lễ trước vài ngày; bài mới có từ khoá nên ra đúng dịp", options: { bold: true, color: H.coral } }],
    { x: 6.35, y: 2.35, w: 3.15, h: 2.5, fontSize: 13, valign: "top" });
  NOTE(s, "Demo: trang Lịch biên tập → chọn Tết → chỉ vào ô mức tăng, đường cong và danh sách bài nên đẩy.");

  // 13 ── Hợp tác
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Ứng dụng DSS" });
  s.addText("Nghệ sĩ A nên feat với ai để có thêm khán giả", { placeholder: "title" });
  card(s, 0.5, 1.3, 4.3, 3.4, H.mist);
  await circleIcon(s, fa.FaMicrophoneAlt, 0.8, 1.55, 0.7, H.violet);
  T(s, "Ví dụ: J97 (13.197 fan)", { x: 1.65, y: 1.6, w: 3.0, h: 0.6, fontFace: "Cambria", fontSize: 17, bold: true, color: H.plum, valign: "middle" });
  const pt = [["MCK", 7952], ["Quang Hùng MasterD", 4844], ["HIEUTHUHAI", 3454]];
  pt.forEach(([n, v], i) => {
    const y = 2.45 + i * 0.7;
    T(s, `${i + 1}. ${n}`, { x: 0.8, y, w: 2.3, h: 0.5, fontSize: 14, bold: i === 0, valign: "middle" });
    s.addShape(pres.shapes.RECTANGLE, { x: 3.0, y: y + 0.12, w: 1.5 * v / 7952, h: 0.26, fill: { color: i === 0 ? H.coral : H.lav }, line: { color: i === 0 ? H.coral : H.lav } });
    T(s, `+${v.toLocaleString("vi-VN")}`, { x: 3.0, y: y + 0.38, w: 1.6, h: 0.25, fontSize: 11, color: H.gray });
  });
  T(s, "fan mới mang lại (fan của B chưa là fan của A)", { x: 0.8, y: 4.4, w: 3.9, h: 0.25, fontSize: 11, italic: true, color: H.gray });
  T(s, [{ text: "Fan = ", options: { bold: true } }, { text: "người tương tác ≥ 2 bài khác nhau của nghệ sĩ trong 12 tháng", options: { breakLine: true } },
    { text: "Xếp theo: ", options: { bold: true } }, { text: "fan mới · tổng fan · lượt tương tác", options: { breakLine: true } },
    { text: "Đã loại 47 kênh tổng hợp và kênh nhạc AI → 86 nghệ sĩ thật", options: { breakLine: true } },
    { text: "Kiểm chứng: trùng fan trước 05/2026 dự báo hợp tác thật sau đó, AUC 0,68 (p < 0,001)", options: { bold: true, color: H.plum } }],
    { x: 5.1, y: 1.35, w: 4.4, h: 3.3, fontSize: 14, valign: "top", paraSpaceAfter: 8 });
  NOTE(s, "Trước khi loại kênh tổng hợp, AUC chỉ 0,54 (không có ý nghĩa). Fan chung giữa nghệ sĩ Việt rất ít nên fan mới gần bằng tổng fan.");

  // 14 ── Demo web
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Ứng dụng DSS" });
  s.addText("Web DSS: gợi ý cập nhật theo thời gian thực", { placeholder: "title" });
  const feats = [[fa.FaUserPlus, "Người dùng demo", "Chọn thể loại → xem bài → mô hình gợi ý lại ngay (< 0,1 giây)"],
    [fa.FaSearch, "Tìm bài hát", "Tìm có dấu/không dấu, bấm Xem để thêm vào lịch sử"],
    [fa.FaSlidersH, "What-if", "Đổi thời điểm, buổi, dịp lễ, chiến lược, trọng số để so sánh"],
    [fa.FaCheckCircle, "Kiểm chứng ✅", "Đánh dấu bài người nghe thật sự nghe trong 7 ngày sau"]];
  for (let i = 0; i < 4; i++) {
    const x = 0.5 + (i % 2) * 4.6, y = 1.3 + Math.floor(i / 2) * 1.6;
    await circleIcon(s, feats[i][0], x, y + 0.1, 0.7, [H.violet, H.teal, H.amber, H.coral][i]);
    T(s, feats[i][1], { x: x + 0.9, y, w: 3.5, h: 0.45, fontFace: "Cambria", fontSize: 17, bold: true, color: H.plum });
    T(s, feats[i][2], { x: x + 0.9, y: y + 0.45, w: 3.5, h: 0.85, fontSize: 14, valign: "top" });
  }
  T(s, "Ví dụ: chọn Bolero, xem 3 bài rap → số bài rap trong top-20 tăng từ 0 lên 14", { x: 0.5, y: 4.65, w: 9, h: 0.4, fontSize: 14, bold: true, color: H.coral });
  NOTE(s, "Không train lại mô hình: hồ sơ người dùng (gu fold-in, nghệ sĩ quen, nhánh, thói quen) cập nhật tức thì rồi mô hình xếp hạng lại. Demo trực tiếp tại đây.");

  // 15 ── Kết luận
  pres.addSection({ title: "Kết luận" });
  s = pres.addSlide({ masterName: "DARK_TITLE", sectionTitle: "Kết luận" });
  T(s, "Kết luận", { x: 0.6, y: 0.5, w: 8.8, h: 0.8, fontFace: "Cambria", fontSize: 36, bold: true, color: "FFFFFF", valign: "middle" });
  const concl = [["Thời gian là ngữ cảnh mạnh nhất", "LightGCN động +5,2 điểm %; độ mới và độ hot chi phối hành vi"],
    ["Học máy xếp hạng thắng trọng số cố định", "56,0% HitRate@20, +6,6 điểm % so với hệ cũ tốt nhất"],
    ["Ngữ cảnh cá nhân có nhưng yếu", "~0,3% đóng góp; giá trị ngữ cảnh nằm ở lịch biên tập"],
    ["Hướng phát triển", "Vector cho bài mới theo nghệ sĩ, mở rộng ứng viên, suất khám phá, dữ liệu lượt nghe thật"]];
  concl.forEach(([t, d], i) => {
    const y = 1.5 + i * 0.85;
    s.addShape(pres.shapes.OVAL, { x: 0.6, y: y + 0.05, w: 0.42, h: 0.42, fill: { color: i === 3 ? H.amber : H.coral }, line: { color: i === 3 ? H.amber : H.coral } });
    T(s, String(i + 1), { x: 0.6, y: y + 0.05, w: 0.42, h: 0.42, align: "center", valign: "middle", bold: true, color: "FFFFFF", fontSize: 14 });
    T(s, t, { x: 1.25, y, w: 8.2, h: 0.35, fontFace: "Cambria", fontSize: 17, bold: true, color: "FFFFFF" });
    T(s, d, { x: 1.25, y: y + 0.35, w: 8.2, h: 0.35, fontSize: 13, color: H.lav });
  });
  T(s, "Cảm ơn thầy/cô và các bạn đã lắng nghe!", { x: 0.6, y: 4.95, w: 8.8, h: 0.35, fontSize: 14, italic: true, color: H.lav });
  NOTE(s, "Tóm tắt 3 phát hiện chính và hướng phát triển; mời hội đồng đặt câu hỏi.");

  const out = path.join(__dirname, "SlideThuyetTrinh_DSS_AmNhac.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("ok", out);
})().catch(e => { console.error(e); process.exit(1); });

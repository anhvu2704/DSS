"""Crawl dữ liệu GỢI Ý ÂM NHẠC VIỆT từ YouTube (lọc cộng tác + thời gian + ngữ cảnh).

Chọn NGHỆ SĨ theo thể loại (search) → lấy MỌI video 1–10 phút của họ (mọi năm đăng; bỏ liên khúc/tổng hợp dài) →
comment + reply từ COMMENT_SINCE (2 năm) tới nay. Client xoay key ở yt_api.py. Ghi vào data_music/ (resume được).

QUY TRÌNH (theo NGHỆ SĨ, có nhãn THỂ LOẠI):
    python crawl_music.py seed     [--pages=2] [--slices=0]                      # tìm nghệ sĩ theo thể loại (100 unit/lần)
    python crawl_music.py channels                                               # channels.list nghệ sĩ
    python crawl_music.py expand   --per-channel=50                              # quét nông mọi kênh (rẻ)
    python crawl_music.py artists  [--per-genre=25] [--min-comments=300]         # chọn nghệ sĩ cân bằng thể loại
    python crawl_music.py expand   --per-channel=300 --selected                  # quét sâu nghệ sĩ đã chọn
    python crawl_music.py comments [--limit=N] [--max-threads=5000]              # comment + reply (có text, thời gian)
    python crawl_music.py meta                                                   # (sửa lỗi) lấy lại metadata từ search_log
    python crawl_music.py snapshot                                               # view/like/comment HẰNG NGÀY
    python crawl_music.py playlists [--users=N]                                  # playlist công khai của user
    python crawl_music.py report                                                 # thống kê thể loại, độ thưa

Lưu ý:
- YouTube KHÔNG cho biết ai xem video nào; tương tác = comment/reply (+ playlist công khai nếu có).
- dislike đã bị YouTube ẩn từ 13/12/2021 → không lấy được. view/like/commentCount chỉ là SỐ ĐO TẠI LÚC GỌI → muốn dùng
  theo thời gian phải chạy `snapshot` hằng ngày; KHÔNG dùng số đo hôm nay làm đặc trưng cho mốc quá khứ (rò rỉ).
- API không có endpoint "các comment của 1 user" → chỉ mở rộng được qua KÊNH nghệ sĩ (expand), không qua user.
"""
import json
import os
import random
import re
import sys
import threading
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)                                    # crawl_v2 đọc api_keys.txt theo đường dẫn tương đối
sys.path.insert(0, ROOT)
import yt_api as C  # noqa: E402  (client riêng, không phụ thuộc crawl_v2.py)

# ─────────────────────────── CONFIG ───────────────────────────
OUT = "data_music"
COMMENTS_DIR = os.path.join(OUT, "comments")
PLAYLIST_DIR = os.path.join(OUT, "playlists")
SINCE, UNTIL = "2025-11-01T00:00:00Z", "2026-11-01T00:00:00Z"   # 12 tháng: lịch sử + train + val + test
SLICE_HOURS = 48                                  # độ dài 1 lát ngẫu nhiên (6 h chỉ ra 3–8 video/100 unit — quá phí)
MUSIC_CAT = "10"
MIN_DURATION_S = 60                               # bỏ Shorts
MAX_DURATION_S = 600                              # ≤ 10 phút: bỏ liên khúc/tổng hợp/album dài (giữ ~96% comment)
COMMENT_SINCE = "2024-11-01T00:00:00Z"            # chỉ lấy comment từ mốc này (2 năm); video thì MỌI năm đăng
MAX_THREADS = 0                                   # 0 = không trần (đã có mốc COMMENT_SINCE chặn chi phí)
EXPAND_PER_CHANNEL = 100
WORKERS = 8
RNG_SEED = 2026

# Truy vấn TÌM NGHỆ SĨ theo thể loại (search trên cả cửa sổ 12 tháng). Nhãn thể loại của truy vấn được lưu vào video
# (query_genres) và dùng làm thể loại dự phòng cho nghệ sĩ.
GENRE_QUERIES = {
    "Bolero/Trữ tình": ["bolero", "nhạc trữ tình", "nhạc vàng"],
    "Ballad": ["ballad việt", "nhạc buồn tâm trạng"],
    "V-Pop": ["vpop official mv", "nhạc trẻ mới nhất"],
    "Rap/Hip-hop": ["rap việt", "hiphop việt"],
    "EDM/Vinahouse": ["vinahouse", "edm việt"],
    "Lofi/Chill": ["lofi chill việt"],
    "Rock/Indie": ["indie việt", "rock việt"],
    "R&B/Soul": ["r&b việt"],
    "Dân ca/Cải lương": ["dân ca", "cải lương"],
    "Nhạc Trịnh/Tiền chiến": ["nhạc trịnh"],
    "Thiếu nhi": ["nhạc thiếu nhi"],
    "Nhạc cách mạng": ["nhạc cách mạng"],
}
ARTISTS_PER_GENRE = 25           # chọn tối đa N nghệ sĩ/thể loại (cân bằng thể loại)
MIN_ARTIST_COMMENTS = 300        # nghệ sĩ phải có ≥ N comment trên các video trong cửa sổ (có fan thật)
MAX_FARM_SHARE = 0.6             # bỏ kênh "re-upload" có > 60% video là liên khúc/karaoke


# ─────────────────────────── THỂ LOẠI NHẠC VIỆT ───────────────────────────
def _unaccent(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


# Thứ tự = ưu tiên khi 1 video khớp nhiều thể loại (thể loại "gốc" trước, dạng biến tấu như EDM/Lofi sau).
# Mỗi mẫu so trên chữ thường CÓ DẤU; mẫu trong VN_PLAIN so thêm trên bản KHÔNG DẤU (tiêu đề hay viết không dấu).
GENRES = [
    ("Thiếu nhi",            [r"thiếu nhi", r"nhạc cho bé", r"bé hát", r"nursery"]),
    ("Dân ca/Cải lương",     [r"cải lương", r"vọng cổ", r"ca cổ", r"dân ca", r"quan họ", r"đờn ca tài tử", r"chầu văn",
                              r"hát xẩm", r"ca trù"]),
    ("Nhạc cách mạng",       [r"nhạc đỏ", r"nhạc cách mạng", r"ca khúc cách mạng"]),
    ("Nhạc Trịnh/Tiền chiến", [r"nhạc trịnh", r"trịnh công sơn", r"tiền chiến"]),
    ("Nhạc tôn giáo",        [r"nhạc phật", r"phật giáo", r"thánh ca", r"nhạc thánh", r"công giáo"]),
    ("Bolero/Trữ tình",      [r"bolero", r"trữ tình", r"nhạc vàng", r"nhạc sến", r"rumba", r"nhạc xưa", r"nhạc lính"]),
    ("Rap/Hip-hop",          [r"\brap\b", r"rap việt", r"hip ?hop", r"\bdrill\b", r"\btrap\b", r"rapper", r"\bdiss\b",
                              r"\bfreestyle\b"]),
    ("R&B/Soul",             [r"r&b", r"\brnb\b", r"\bsoul\b"]),
    ("Rock/Indie",           [r"\brock\b", r"\bindie\b", r"\bban nhạc\b", r"\bmetal\b"]),
    ("Ballad",               [r"ballad", r"nhạc buồn", r"tâm trạng", r"acoustic", r"thất tình"]),
    ("EDM/Vinahouse",        [r"\bedm\b", r"vinahouse", r"nonstop", r"\bhouse\b", r"\bphonk\b", r"bass boosted",
                              r"\bdj\b", r"bay phòng"]),
    ("Lofi/Chill",           [r"lo-?fi", r"\bchill\b"]),
    ("V-Pop",                [r"v-?pop", r"nhạc trẻ", r"official m/?v", r"\bm/?v\b", r"official music video",
                              r"official audio", r"official lyric"]),
]
VN_PLAIN = {"Bolero/Trữ tình": [r"tru tinh", r"nhac vang", r"nhac xua"], "Dân ca/Cải lương": [r"cai luong", r"dan ca"],
            "Nhạc Trịnh/Tiền chiến": [r"nhac trinh"], "Thiếu nhi": [r"thieu nhi"], "Ballad": [r"nhac buon"],
            "V-Pop": [r"nhac tre"]}
TOPIC_TO_GENRE = {"Hip_hop_music": "Rap/Hip-hop", "Electronic_music": "EDM/Vinahouse", "Rock_music": "Rock/Indie",
                  "Independent_music": "Rock/Indie", "Rhythm_and_blues": "R&B/Soul", "Soul_music": "R&B/Soul",
                  "Christian_music": "Nhạc tôn giáo", "Pop_music": "V-Pop", "Classical_music": "Khác",
                  "Jazz": "Khác", "Country_music": "Khác", "Reggae": "Khác"}
# Dạng phát hành (khác thể loại): cùng 1 bài có thể có MV, lyric, cover, remix, karaoke…
VERSIONS = [("karaoke", r"karaoke|\bbeat\b|instrumental|\bsong ca karaoke"), ("cover", r"\bcover\b"),
            ("remix", r"remix|vinahouse|\bedm\b"), ("lofi", r"lo-?fi|speed ?up|sped up|slowed"),
            ("live", r"\blive\b|liveshow|live stage|biểu diễn"), ("lyric", r"lyrics?\b|lời bài hát|video lyric"),
            ("official", r"official|\bm/?v\b"), ("liên khúc", r"liên khúc|\blk\b|playlist|tuyển tập|nonstop|mashup|medley|test loa|nhạc test|"
                           r"không quảng cáo|tổng hợp")]
# chỉ các chữ RIÊNG tiếng Việt (á, é, ê, ô… cũng có trong tiếng Tây Ban Nha/Pháp/Bồ → không dùng)
VI_CHARS = re.compile(r"[ăđơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]", re.I)
SHORTS = re.compile(r"#shorts?\b", re.I)


def classify(v):
    """→ (thể loại chính, [mọi thể loại khớp], [dạng phát hành], is_vi). Dựa trên tiêu đề + tags + hashtag mô tả +
    topicCategories. Luật từ khoá → độ chính xác vừa phải; xem cột genre_source để biết suy từ đâu."""
    desc_tags = " ".join(re.findall(r"#\w+", v.get("description") or "")[:15])
    title = (v.get("title") or "").lower()
    text = " ".join([title, " ".join(v.get("tags") or []), desc_tags]).lower()

    def match(t):
        p_ = _unaccent(t)
        return [g for g, pats in GENRES
                if any(re.search(p, t) for p in pats) or any(re.search(p, p_) for p in VN_PLAIN.get(g, []))]
    hits, src = match(title), "tiêu đề"                                  # tiêu đề đáng tin hơn tags (tags hay nhồi)
    if not hits:
        hits, src = match(text), "tags/hashtag"
    if not hits:
        topics = [t.rsplit("/", 1)[-1] for t in v.get("topic_categories") or []]
        hits = [TOPIC_TO_GENRE[t] for t in topics if t in TOPIC_TO_GENRE] or ["Khác"]
        src = "topicCategories" if hits != ["Khác"] else "không rõ"
    vers = [n for n, p in VERSIONS if re.search(p, text)]
    is_vi = bool(VI_CHARS.search(v.get("title") or "")) or (v.get("default_audio_language") or "").startswith("vi")
    return hits[0], hits, vers, is_vi, src


# ─────────────────────────── TIỆN ÍCH ───────────────────────────
def _path(name):
    return os.path.join(OUT, name)


def _arg(name, default):
    for a in sys.argv[2:]:
        if a.startswith(f"--{name}="):
            return type(default)(a.split("=", 1)[1])
    return default


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path, tries=10):
    """Đọc JSON trên Google Drive: file vừa ghi có thể đang được đồng bộ (đọc ra rỗng/dở) → thử lại, rồi bỏ qua."""
    for i in range(tries):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, PermissionError, OSError):
            time.sleep(0.3 * (i + 1))
    print(f"⚠️ bỏ qua file không đọc được: {path}")
    return {}


def load_videos():
    return C.load_json(_path("videos.json"), {})


def save_videos(v):
    C.save_json(_path("videos.json"), v)


def label(rec, source):
    g, gs, vers, is_vi, gsrc = classify(rec)
    shorts = bool(SHORTS.search((rec.get("title") or "") + " " + (rec.get("description") or "")))
    rec.update(genre=g, genres=gs, versions=vers, is_vi=is_vi, genre_source=gsrc, source=source, is_shorts=shorts,
               # không giới hạn NĂM ĐĂNG (bài cũ vẫn được nghe/comment); chỉ bỏ video đăng sau UNTIL
               eligible=(rec["category_id"] == MUSIC_CAT and MIN_DURATION_S < rec["duration_s"] <= MAX_DURATION_S
                         and not shorts and rec["live"] == "none" and is_vi and rec["published_at"] < UNTIL))
    return rec


def step_reclassify(_=None):
    """Gán lại thể loại/eligible cho mọi video đã có (không gọi API) — chạy sau khi sửa luật phân loại."""
    vs = load_videos()
    chans = C.load_json(_path("channels.json"), {})
    for r in vs.values():
        label(r, r.get("source", "seed"))
        r.pop("song_key", None); r.pop("is_original", None)            # bỏ trường chống trùng tên bài (không dùng)
        r["channel"] = r.get("channel") or (chans.get(r["channel_id"]) or {}).get("title")
    save_videos(vs)
    e = [v for v in vs.values() if v.get("eligible")]
    print(f"✅ gán lại {len(vs)} video | eligible {len(e)}")


def add_meta(yt, ids, source, query_genre=None, videos=None):
    """videos.list cho id chưa có → thêm vào videos.json kèm thể loại. Trả số video mới.
    videos=dict đang giữ trong RAM → KHÔNG ghi file (người gọi tự save theo lô; videos.json vài chục MB, ghi lại
    sau mỗi kênh trên Google Drive rất chậm)."""
    own = videos is None
    if own:
        videos = load_videos()
    new = [i for i in dict.fromkeys(ids) if i not in videos]
    for rec in C.fetch_videos_meta(yt, new):
        videos[rec["video_id"]] = label(rec, source)
    if query_genre:
        for i in ids:
            if i in videos and query_genre not in videos[i].setdefault("query_genres", []):
                videos[i]["query_genres"].append(query_genre)
    if own:
        save_videos(videos)
    return len(new)


# ─────────────────────────── BƯỚC 1: SEED (lát thời gian ngẫu nhiên) ───────────────────────────
def step_seed(yt):
    # mặc định KHÔNG dùng lát ngẫu nhiên không từ khoá (chỉ ~27% kết quả là nhạc Việt → tốn quota); --slices=N để bật
    n_slices, n_gq, pages = _arg("slices", 0), _arg("genre-queries", len(GENRE_QUERIES)), _arg("pages", 1)
    log_path = _path("search_log.jsonl")
    done = set()
    if os.path.exists(log_path):
        with open(log_path, encoding="utf-8") as f:
            done = {json.loads(l)["key"] for l in f}
    rng = random.Random(RNG_SEED + len(done))
    t0, t1 = datetime.fromisoformat(SINCE[:-1]), datetime.fromisoformat(UNTIL[:-1])
    n_slots = int((t1 - t0).total_seconds() // (SLICE_HOURS * 3600))
    # (thể loại, từ khoá, bắt đầu, số giờ, order). Tìm nghệ sĩ: cả cửa sổ, order=viewCount (nghệ sĩ có khán giả).
    jobs = [(None, None, t0 + timedelta(hours=s * SLICE_HOURS), SLICE_HOURS, "date")
            for s in rng.sample(range(n_slots), n_slices)]
    span_all = int((t1 - t0).total_seconds() // 3600)
    jobs += [(g, q, t0, span_all, "viewCount") for g, qs in list(GENRE_QUERIES.items())[:n_gq] for q in qs]
    n_new = 0
    with open(log_path, "a", encoding="utf-8") as log:
        for g, q, a, span, order in jobs:
            key = f"{q}|{_iso(a)}|{span}|{order}|p{pages}"
            if key in done:
                continue
            token, got = None, []
            for _ in range(pages):
                params = dict(part="id", type="video", videoCategoryId=MUSIC_CAT, regionCode="VN",
                              relevanceLanguage="vi", order=order, maxResults=50, safeSearch="none",
                              publishedAfter=_iso(a), publishedBefore=_iso(a + timedelta(hours=span)), pageToken=token)
                if q:
                    params["q"] = q
                resp = yt.get("search", cost=100, **params)
                got += [it["id"]["videoId"] for it in resp.get("items", []) if it["id"].get("videoId")]
                token = resp.get("nextPageToken")
                if not token:
                    break
            log.write(json.dumps({"key": key, "genre": g, "q": q, "after": _iso(a), "hours": span, "order": order,
                                  "ids": got, "at": C.now_iso()}, ensure_ascii=False) + "\n")
            n_new += add_meta(yt, got, "seed", g)
            print(f"🔎 {g or 'ngẫu nhiên':<22} {('q=' + q) if q else '':<24} → {len(got)} video", flush=True)
    print(f"✅ seed: {n_new} video mới → {_path('videos.json')}")
    yt.report()


def step_meta(yt):
    """Lấy lại metadata cho id trong search_log chưa có trong videos.json (vd. bị ngắt giữa chừng)."""
    ids = []
    with open(_path("search_log.jsonl"), encoding="utf-8") as f:
        for l in f:
            ids += json.loads(l)["ids"]
    print(f"✅ meta: {add_meta(yt, ids, 'seed')} video mới"); yt.report()


# ─────────────────────────── BƯỚC 2: NGHỆ SĨ + MỞ RỘNG ───────────────────────────
def step_channels(yt):
    videos = load_videos()
    chans = C.load_json(_path("channels.json"), {})
    need = sorted({v["channel_id"] for v in videos.values() if v.get("eligible")} - set(chans))
    for batch in C.chunks(need, 50):
        resp = yt.get("channels", part="snippet,statistics,contentDetails,topicDetails,brandingSettings",
                      id=",".join(batch))
        for it in resp.get("items", []):
            sn, st = it["snippet"], it.get("statistics", {})
            chans[it["id"]] = {
                "channel_id": it["id"], "title": sn.get("title", ""), "handle": sn.get("customUrl", ""),
                "country": sn.get("country"), "created_at": sn.get("publishedAt", ""),
                "subscribers": int(st.get("subscriberCount", 0)), "hidden_subscribers": st.get("hiddenSubscriberCount"),
                "total_views": int(st.get("viewCount", 0)), "video_count": int(st.get("videoCount", 0)),
                "uploads_playlist": it["contentDetails"]["relatedPlaylists"]["uploads"],
                "topic_categories": it.get("topicDetails", {}).get("topicCategories", []),
                "keywords": it.get("brandingSettings", {}).get("channel", {}).get("keywords", ""),
                "crawled_at": C.now_iso()}
    C.save_json(_path("channels.json"), chans)
    print(f"✅ {len(need)} kênh mới, tổng {len(chans)} → {_path('channels.json')}"); yt.report()


def load_artists():
    return C.load_json(_path("artists.json"), {})


def step_artists(_=None):
    """Chọn nghệ sĩ (không gọi API): gộp video trong cửa sổ theo kênh → thể loại chính của nghệ sĩ, tổng comment,
    tỉ lệ video liên khúc/karaoke (kênh re-upload). Chọn tối đa ARTISTS_PER_GENRE nghệ sĩ/thể loại, ≥ MIN comment.
    Chạy SAU `expand --per-channel=50` (để mỗi kênh có đủ video mà đánh giá).
    ⚠️ commentCount đo hôm nay → chỉ dùng để CHỌN NGHỆ SĨ (như chọn kênh game), không lọc video, không làm đặc trưng."""
    import pandas as pd
    per_genre = _arg("per-genre", ARTISTS_PER_GENRE)
    min_c = _arg("min-comments", MIN_ARTIST_COMMENTS)
    chans = C.load_json(_path("channels.json"), {})
    v = pd.DataFrame(load_videos().values())
    v = v[v.eligible & (v.published_at >= SINCE) & (v.published_at < UNTIL)].copy()
    v["farm"] = v.versions.map(lambda x: bool({"liên khúc", "karaoke"} & set(x)))
    v["qg"] = v.get("query_genres", pd.Series([[]] * len(v), index=v.index)).map(
        lambda x: x if isinstance(x, list) else [])
    rows = []
    for cid, g in v.groupby("channel_id"):
        known = g.genre[g.genre != "Khác"]
        dist = known.value_counts(normalize=True).round(3).to_dict()
        qg = pd.Series([x for xs in g.qg for x in xs]).value_counts()
        genre = known.mode().iloc[0] if len(known) else (qg.index[0] if len(qg) else "Khác")
        c = chans.get(cid, {})
        rows.append({"channel_id": cid, "title": c.get("title", ""), "genre": genre, "genre_dist": dist,
                     "n_videos_window": len(g), "comments_window": int(g.comments.fillna(0).sum()),
                     "farm_share": round(g.farm.mean(), 3), "subscribers": c.get("subscribers"),
                     "country": c.get("country")})
    a = pd.DataFrame(rows)
    ok = (a.comments_window >= min_c) & (a.farm_share <= MAX_FARM_SHARE) & (a.genre != "Khác")
    a["selected"] = False
    for g, grp in a[ok].groupby("genre"):
        a.loc[grp.nlargest(per_genre, "comments_window").index, "selected"] = True
    C.save_json(_path("artists.json"), {r["channel_id"]: r for r in a.to_dict("records")})
    s = a[a.selected]
    print(f"✅ {len(a)} kênh → chọn {len(s)} nghệ sĩ → {_path('artists.json')}")
    print(s.groupby("genre").agg(nghệ_sĩ=("channel_id", "size"), comment=("comments_window", "sum"),
                                 video=("n_videos_window", "sum")).to_string())
    print("\nBị loại:", f"ít comment {(a.comments_window < min_c).sum()},", f"re-upload {(a.farm_share > MAX_FARM_SHARE).sum()},",
          f"không rõ thể loại {(a.genre == 'Khác').sum()}")


def step_expand(yt):
    """Thêm video của các nghệ sĩ đã có (playlistItems ~1 unit/50 video) → đồ thị dày hơn (user quay lại cùng nghệ sĩ).
    Chỉ giữ video đăng trong [SINCE, UNTIL). --selected: chỉ nghệ sĩ đã chọn ở `artists` (dùng cho lần quét sâu)."""
    per = _arg("per-channel", EXPAND_PER_CHANNEL)
    chans = C.load_json(_path("channels.json"), {})
    if "--selected" in sys.argv:
        sel = {k for k, r in load_artists().items() if r["selected"]}
        chans = {k: c for k, c in chans.items() if k in sel}
    state = C.load_json(_path("expand_state.json"), {})
    vs, pending = load_videos(), 0
    try:
        for cid, c in chans.items():
            if state.get(cid, 0) >= per:
                continue
            ids = C.list_uploads(yt, c["uploads_playlist"], per)
            n = add_meta(yt, ids, "expand", videos=vs)
            state[cid] = per
            pending += 1
            print(f"📡 {c['title'][:30]:<30} +{n} video", flush=True)
            if pending >= 20:                                          # ghi theo lô 20 kênh
                save_videos(vs); C.save_json(_path("expand_state.json"), state); pending = 0
    finally:                                                           # kể cả khi hết quota giữa chừng
        save_videos(vs); C.save_json(_path("expand_state.json"), state)
        yt.report()


# ─────────────────────────── BƯỚC 3: COMMENT ───────────────────────────
def step_comments(yt):
    max_threads = _arg("max-threads", MAX_THREADS)
    since = _arg("since", COMMENT_SINCE)
    limit = _arg("limit", 0)
    os.makedirs(COMMENTS_DIR, exist_ok=True)
    videos = load_videos()
    sel = {k for k, r in load_artists().items() if r["selected"]}       # có artists.json → chỉ nghệ sĩ đã chọn
    # bỏ video commentCount = 0/None (đo hôm nay → chắc chắn không có comment nào trong cửa sổ; tiết kiệm ~9% lượt gọi)
    todo = [v for v in videos.values() if v.get("eligible") and (not sel or v["channel_id"] in sel)
            and v.get("comments") and not os.path.exists(os.path.join(COMMENTS_DIR, v["video_id"] + ".json"))]
    random.Random(RNG_SEED).shuffle(todo)                              # trộn thể loại/nghệ sĩ nếu dừng giữa chừng
    if limit:
        todo = todo[:limit]
    print(f"🚀 crawl comment {len(todo)} video (comment từ {since[:10]}, trần {max_threads or 'không'})", flush=True)
    stop, cnt, t0 = threading.Event(), {"done": 0, "rec": 0}, time.time()

    def work(v):
        if stop.is_set():
            return
        status = "ok"
        try:
            threads = C.crawl_comments(yt, v["video_id"], v["channel_id"], since, max_threads,
                                       with_replies="--replies" in sys.argv)   # mặc định KHÔNG lấy reply
        except C.CommentsDisabled:
            threads, status = [], "comments_disabled"
        except C.NotFound:
            threads, status = [], "not_found"
        if stop.is_set():
            return
        C.save_json(os.path.join(COMMENTS_DIR, v["video_id"] + ".json"), {
            "video_id": v["video_id"], "channel_id": v["channel_id"], "status": status, "crawled_at": C.now_iso(),
            "thread_order": C.THREAD_ORDER, "max_threads": max_threads, "comment_since": since,
            "with_replies": "--replies" in sys.argv, "threads": threads,
            "selected_by": v.get("source"), "genre": v.get("genre")})
        n = len(threads) + sum(len(t["replies"]) for t in threads)
        with yt.lock:
            cnt["done"] += 1; cnt["rec"] += n
            print(f"[{cnt['done']}/{len(todo)}] {v['genre'][:16]:<16} {v['video_id']} {n:>6,} bản ghi"
                  f"{'' if status == 'ok' else ' 🚫 ' + status} | ~{sum(yt.used.values()):,} unit", flush=True)

    try:
        with ThreadPoolExecutor(WORKERS) as ex:
            futs = [ex.submit(work, v) for v in todo]
            for f in as_completed(futs):
                try:
                    f.result()
                except C.AllKeysExhaustedError:
                    if not stop.is_set():
                        stop.set(); print("🚨 hết quota — chạy lại sau khi reset (~14–15h VN)")
                        for o in futs:
                            o.cancel()
                except Exception as e:
                    print(f"⚠️ lỗi: {e}")
    finally:
        yt.report()
        print(f"xong {cnt['done']} video, {cnt['rec']:,} bản ghi, {(time.time() - t0) / 60:.1f} phút")


# ─────────────────────────── BƯỚC 4: SNAPSHOT view/like/comment ───────────────────────────
def step_snapshot(yt):
    """Chụp view/like/commentCount của MỌI video eligible (1 unit/50 video). Chạy 1 lần/ngày → chuỗi thời gian."""
    videos = load_videos()
    sel = {k for k, r in load_artists().items() if r["selected"]}     # chỉ nghệ sĩ đã chọn (nếu đã chọn)
    ids = [i for i, v in videos.items() if v.get("eligible") and (not sel or v["channel_id"] in sel)]
    ts, n = C.now_iso(), 0
    with open(_path("snapshots.jsonl"), "a", encoding="utf-8") as f:
        for batch in C.chunks(ids, 50):
            resp = yt.get("videos", part="statistics", id=",".join(batch))
            for it in resp.get("items", []):
                st = it.get("statistics", {})
                f.write(json.dumps({"snapshot_at": ts, "video_id": it["id"],
                                    "views": int(st.get("viewCount", 0)),
                                    "likes": int(st["likeCount"]) if "likeCount" in st else None,   # None = chủ kênh ẩn
                                    "comments": int(st["commentCount"]) if "commentCount" in st else None}) + "\n")
                n += 1
    print(f"✅ snapshot {ts}: {n} video → {_path('snapshots.jsonl')} (dislike: YouTube đã ẩn, không lấy được)")
    yt.report()


# ─────────────────────────── BƯỚC 5: PLAYLIST CÔNG KHAI CỦA USER ───────────────────────────
def step_playlists(yt):
    """Với N user comment nhiều nhất: playlists.list(channelId) → playlistItems. Phần lớn user không có playlist
    công khai; giữ lại để giao với tập bài hát lúc xử lý (cạnh user–bài 'đã thêm vào playlist')."""
    n_users, max_pl, max_items = _arg("users", 50), 10, 200
    os.makedirs(PLAYLIST_DIR, exist_ok=True)
    cnt = Counter()
    for fn in [f for f in os.listdir(COMMENTS_DIR) if f.endswith('.json')]:
        d = _read_json(os.path.join(COMMENTS_DIR, fn))
        for t in d.get("threads", []):
            for c in [t] + t.get("replies", []):
                if c.get("author_channel_id"):
                    cnt[c["author_channel_id"]] += 1
    # BỎ kênh nghệ sĩ/chủ kênh: họ comment nhiều nhất (trả lời fan) và playlist của họ là video CỦA CHÍNH HỌ (quảng bá),
    # không phải gu nghe. (Lúc xử lý cũng phải bỏ comment có author_channel_id == channel_id của video.)
    artists = set(C.load_json(_path("channels.json"), {}))
    users = [u for u, _ in cnt.most_common() if u not in artists
             and not os.path.exists(os.path.join(PLAYLIST_DIR, u + ".json"))][:n_users]
    has = 0
    for u in users:
        pls = []
        try:
            resp = yt.get("playlists", part="snippet,contentDetails", channelId=u, maxResults=50)
            for p in resp.get("items", [])[:max_pl]:
                items, token = [], None
                while len(items) < max_items:
                    r = yt.get("playlistItems", part="snippet,contentDetails", playlistId=p["id"], maxResults=50,
                               pageToken=token)
                    # snippet.publishedAt = LÚC USER THÊM bài vào playlist (log thời gian của cạnh user–bài)
                    items += [{"video_id": i["contentDetails"]["videoId"],
                               "added_at": i["snippet"].get("publishedAt"),
                               "video_published_at": i["contentDetails"].get("videoPublishedAt"),
                               "position": i["snippet"].get("position")} for i in r.get("items", [])]
                    token = r.get("nextPageToken")
                    if not token:
                        break
                pls.append({"playlist_id": p["id"], "title": p["snippet"].get("title"),
                            "published_at": p["snippet"].get("publishedAt"), "items": items})
        except C.NotFound:
            pass
        has += bool(pls)
        C.save_json(os.path.join(PLAYLIST_DIR, u + ".json"), {"user_id": u, "crawled_at": C.now_iso(), "playlists": pls})
    print(f"✅ {len(users)} user, {has} có playlist công khai → {PLAYLIST_DIR}/"); yt.report()


# ─────────────────────────── BÁO CÁO ───────────────────────────
def step_report(_=None):
    import pandas as pd
    v = pd.DataFrame(load_videos().values())
    if v.empty:
        return print("chưa có video")
    print(f"Video đã lấy metadata: {len(v):,} | eligible (Music, >60s, không live, tiếng Việt): {int(v.eligible.sum()):,}")
    e = v[v.eligible]
    print("\nThể loại (video eligible):"); print(e.genre.value_counts().to_string())
    print("\nNguồn gán thể loại:"); print(e.genre_source.value_counts().to_string())
    print("\nDạng phát hành:"); print(e.versions.explode().value_counts().to_string())
    users, rows = Counter(), 0
    if os.path.isdir(COMMENTS_DIR):
        for fn in [f for f in os.listdir(COMMENTS_DIR) if f.endswith('.json')]:
            d = _read_json(os.path.join(COMMENTS_DIR, fn))
            vs = set()
            for t in d.get("threads", []):
                for c in [t] + t.get("replies", []):
                    rows += 1
                    if c.get("author_channel_id"):
                        vs.add(c["author_channel_id"])
            users.update(vs)                                           # đếm số VIDEO khác nhau mỗi user comment
        n = pd.Series(users)
        print(f"\nComment+reply: {rows:,} | user: {len(n):,} | user ≥2 video: {(n >= 2).sum():,} | "
              f"≥5 video: {(n >= 5).sum():,}  ← cần đủ lớn (≥ ~20k) mới train lọc cộng tác được")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    steps = {"seed": step_seed, "meta": step_meta, "channels": step_channels, "expand": step_expand,
             "comments": step_comments, "snapshot": step_snapshot, "playlists": step_playlists, "report": step_report,
             "reclassify": step_reclassify, "artists": step_artists}
    if cmd not in steps:
        sys.exit(__doc__)
    keys = C.load_keys()                     # XOAY VÒNG mọi key trong api_keys.txt (hết quota key này → key kế)
    if "--one-key" in sys.argv:
        keys = keys[:1]
    if cmd not in ("report", "reclassify", "artists"):
        print(f"🔑 {len(keys)} key xoay vòng")
    steps[cmd](None if cmd in ("report", "reclassify", "artists") else C.YT(keys))

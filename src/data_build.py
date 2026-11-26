"""
Dựng dataset TĂNG DẦN từ dữ liệu crawl (data_v2/) → work/ (Parquet).

    from src.data_build import build, load_interactions, load_videos, load_channels
    build()            # chỉ đọc file video MỚI / crawl lại kể từ lần trước (manifest theo mtime)

Output:
  work/interactions/part-*.parquet   1 dòng = 1 comment hoặc reply (user, video, kênh, thời điểm, like, đích reply)
  work/videos.parquet                metadata ~97k video đã quét (tiêu đề, thumbnail, view, thời lượng…)
  work/channels.parquet              115 kênh (subscriber, thể loại…)
  work/build_manifest.json           video_id → mtime file đã xử lý
"""
import glob
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from .paths import DATA, ROOT, WORK, work_path

MENTION = re.compile(r"@([^\s@]+)")
MANIFEST = os.path.join(WORK, "build_manifest.json")


def _safe_replace(src, dst, tries=60):
    """Google Drive for Desktop khoá file vừa ghi trong lúc đồng bộ (WinError 32) → chờ rồi thử lại."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(min(0.2 * (i + 1), 2.0))
    os.replace(src, dst)


def _uid(item):
    """Định danh user: authorChannelId (ổn định); thiếu thì dùng tên hiển thị."""
    return item.get("author_channel_id") or ("name:" + (item.get("author") or ""))


def _handle(item):
    return (item.get("author") or "").lstrip("@").lower()


def parse_video_file(path):
    """1 file data_v2/comments/<video_id>.json → list dòng tương tác."""
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    vid, ch, crawled = d["video_id"], d["channel_id"], d.get("crawled_at")
    rows = []
    for t in d.get("threads") or []:
        top_uid = _uid(t)
        rows.append((t["comment_id"], 0, vid, ch, top_uid, t.get("author") or "", t.get("published_at"),
                     int(t.get("like_count") or 0), None, None, len(t.get("text") or ""), crawled))
        reps = t.get("replies") or []
        # người tham gia thread → giải nghĩa @mention CHÍNH XÁC theo handle (không so khớp chuỗi con)
        part = {_handle(t): top_uid}
        for r in reps:
            part.setdefault(_handle(r), _uid(r))
        for r in reps:
            ruid, text = _uid(r), r.get("text") or ""
            target = top_uid
            for m in MENTION.findall(text):
                h = m.rstrip(",.:;!?)]}'\"…").lower()
                if h in part and part[h] != ruid:
                    target = part[h]
                    break
            rows.append((r["reply_id"], 1, vid, ch, ruid, r.get("author") or "", r.get("published_at"),
                         int(r.get("like_count") or 0), r.get("parent_id"), target, len(text), crawled))
    return rows


COLS = ["rid", "kind", "video_id", "channel_id", "user_id", "handle", "ts", "likes", "parent_id", "target_user",
        "text_len", "crawled_at"]


def build(workers=32, log=print):
    """Đọc các file comment MỚI/ĐỔI → ghi 1 shard parquet mới. Metadata video/kênh ghi lại toàn bộ (nhẹ)."""
    os.makedirs(os.path.join(WORK, "interactions"), exist_ok=True)
    manifest = json.load(open(MANIFEST, encoding="utf-8")) if os.path.exists(MANIFEST) else {}
    files = glob.glob(os.path.join(DATA, "comments", "*.json"))
    todo = []
    for p in files:
        vid, mt = os.path.basename(p)[:-5], os.path.getmtime(p)
        if manifest.get(vid) != mt:
            todo.append((vid, p, mt))
    log(f"📦 {len(files):,} video đã crawl | đã xử lý {len(manifest):,} | mới/đổi: {len(todo):,}")
    t0 = time.time()
    if todo:
        rows = []
        with ThreadPoolExecutor(workers) as ex:
            for i, r in enumerate(ex.map(lambda x: parse_video_file(x[1]), todo), 1):
                rows.extend(r)
                if i % 1000 == 0:
                    log(f"   … {i:,}/{len(todo):,} file, {len(rows):,} dòng ({time.time() - t0:,.0f}s)")
        df = pd.DataFrame(rows, columns=COLS)
        df["kind"] = df["kind"].astype("int8")
        df["likes"] = df["likes"].astype("int32")
        df["text_len"] = df["text_len"].astype("int32")
        df["ts"] = pd.to_datetime(df["ts"], utc=True, errors="coerce")
        df["crawled_at"] = pd.to_datetime(df["crawled_at"], utc=True, errors="coerce")
        part = os.path.join(WORK, "interactions", f"part-{time.strftime('%Y%m%d-%H%M%S')}.parquet")
        df.to_parquet(part, index=False)
        for vid, _, mt in todo:
            manifest[vid] = mt
        tmp = MANIFEST + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        _safe_replace(tmp, MANIFEST)
        log(f"   ✅ {len(df):,} dòng → {os.path.relpath(part, ROOT)} ({time.time() - t0:,.0f}s)")

    # ── metadata video & kênh ──
    vids = json.load(open(os.path.join(DATA, "videos.json"), encoding="utf-8"))
    v = pd.DataFrame(list(vids.values()))
    v["n_tags"] = v["tags"].apply(lambda t: len(t) if isinstance(t, list) else 0)
    v["tags"] = v["tags"].apply(lambda t: "|".join(t) if isinstance(t, list) else "")
    v["topic_categories"] = v["topic_categories"].apply(lambda t: "|".join(x.rsplit("/", 1)[-1] for x in t)
                                                        if isinstance(t, list) else "")
    v["published_at"] = pd.to_datetime(v["published_at"], utc=True, errors="coerce")
    v["crawled"] = v["video_id"].isin({os.path.basename(p)[:-5] for p in files})
    v.to_parquet(work_path("videos.parquet"), index=False)
    ch = pd.DataFrame(list(json.load(open(os.path.join(DATA, "channels.json"), encoding="utf-8")).values()))
    ch.to_parquet(work_path("channels.parquet"), index=False)
    log(f"   ✅ metadata: {len(v):,} video ({int(v['crawled'].sum()):,} đã crawl comment), {len(ch)} kênh")


def load_interactions(columns=None):
    """Gộp các shard; video crawl lại → giữ bản crawl mới nhất của mỗi comment/reply."""
    parts = sorted(glob.glob(os.path.join(WORK, "interactions", "part-*.parquet")))
    if not parts:
        raise FileNotFoundError("Chưa có work/interactions — chạy build() trước")
    cols = None if columns is None else sorted(set(columns) | {"rid", "crawled_at"})
    df = pd.concat([pd.read_parquet(p, columns=cols) for p in parts], ignore_index=True)
    if len(parts) > 1:
        df = df.sort_values("crawled_at").drop_duplicates("rid", keep="last")
    df = df.dropna(subset=["ts"]).reset_index(drop=True)
    return df if columns is None else df[[c for c in columns]]


def clean_interactions(inter, videos=None, bot_per_day=100, log=print):
    """TIỀN XỬ LÝ (dùng chung EDA + 2 đề tài). Trả về (inter sạch, bảng báo cáo từng bước).
    1. Bỏ comment/reply của CHÍNH CHỦ KÊNH (user_id == channel_id): chủ kênh không phải khán giả.
    2. Bỏ tài khoản spam/bot: có ngày nào > bot_per_day tương tác.
    3. CẮT KIỂM DUYỆT (censoring): mỗi video chỉ quan sát được comment tới lúc crawl → sau thời điểm crawl SỚM NHẤT
       dữ liệu bị thiếu không đều giữa các video (tuần cuối tụt mạnh) → cắt mọi tương tác sau mốc đó.
    4. CẮT THEO VIDEO ĐƯỢC CHỌN (cần `videos`): crawler chỉ chọn video đăng ≥ 7 ngày trước lúc lập danh sách → video
       đăng sau ngày đăng MUỘN NHẤT của các video đã crawl hoàn toàn vắng mặt (mà ~70% comment rơi vào video < 30 ngày
       tuổi) → cắt mọi tương tác sau mốc đó để cửa sổ test không bị thiếu video mới.
    Cần cột: user_id, channel_id, ts, crawled_at."""
    rep = [("ban đầu", len(inter), inter["user_id"].nunique())]
    x = inter[inter["user_id"] != inter["channel_id"]]
    rep.append(("− comment của chính chủ kênh", len(x), x["user_id"].nunique()))
    day = x.groupby([x["user_id"], x["ts"].dt.floor("D")]).size()
    bots = day[day > bot_per_day].index.get_level_values(0).unique()
    x = x[~x["user_id"].isin(bots)]
    rep.append((f"− {len(bots)} tài khoản spam/bot (> {bot_per_day} tương tác/ngày)", len(x), x["user_id"].nunique()))
    t_cut = pd.to_datetime(x["crawled_at"], utc=True).min()
    x = x[x["ts"] < t_cut].reset_index(drop=True)
    rep.append((f"− sau mốc crawl sớm nhất ({t_cut:%Y-%m-%d %H:%M} UTC)", len(x), x["user_id"].nunique()))
    if videos is not None:
        v = videos[videos["video_id"].isin(x["video_id"].unique())]
        t_pub = pd.to_datetime(v["published_at"], utc=True).max()
        if pd.notna(t_pub) and t_pub < t_cut:
            x = x[x["ts"] < t_pub].reset_index(drop=True)
            rep.append((f"− sau ngày đăng của video mới nhất được crawl ({t_pub:%Y-%m-%d %H:%M} UTC)", len(x),
                        x["user_id"].nunique()))
    rep = pd.DataFrame(rep, columns=["bước", "tương tác", "user"])
    rep["bị loại"] = (-rep["tương tác"].diff()).fillna(0).astype(int)
    log(rep.to_string(index=False))
    return x, rep


def load_videos():
    return pd.read_parquet(os.path.join(WORK, "videos.parquet"))


def load_channels():
    return pd.read_parquet(os.path.join(WORK, "channels.parquet"))

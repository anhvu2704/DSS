"""
crawl_v2.py — YouTube KOL crawler v2 (dữ liệu cho đề tài DSS)
─────────────────────────────────────────────────────────────
Các bước (chạy lần lượt, bước nào cũng resume được):

    python crawl_v2.py channels    # thông tin kênh (subs, views, video count...)      ~1 unit/50 kênh
    python crawl_v2.py videos      # quét uploads + metadata video, chọn video cần crawl ~15 unit/kênh
    python crawl_v2.py plan        # thống kê video đã chọn + ước tính quota (không gọi API)
    python crawl_v2.py comments    # crawl comment + reply (tốn quota nhất, chạy nhiều ngày được)
    python crawl_v2.py comments --limit=5   # chỉ crawl 5 video (chạy thử)
    python crawl_v2.py snapshot    # chụp stats các video mới đăng (chạy định kỳ, vd 6h/lần)
    python crawl_v2.py all         # channels → videos → comments

Input : channels.json, api_keys.txt
Output: data_v2/  (channels.json, videos.json, selected_videos.json,
                   comments/<video_id>.json, snapshots.jsonl)
Sau khi crawl: chờ Google Drive đồng bộ → trên Colab chạy notebooks/01_data_eda_graph.ipynb (build() tăng dần)
"""

import json
import math
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import requests


def _safe_replace(src, dst, tries=60):
    """os.replace có thử lại: Google Drive for Desktop (G:\\My Drive) khoá file vừa ghi trong lúc đồng bộ
    → PermissionError [WinError 32]. Chờ Drive nhả khoá rồi thử lại (tối đa ~1 phút)."""
    import time as _t
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            _t.sleep(min(0.2 * (i + 1), 2.0))
    os.replace(src, dst)

sys.stdout.reconfigure(encoding="utf-8")

# ─────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────
CHANNELS_FILE = "channels.json"
KEYS_FILE     = "api_keys.txt"
OUT_DIR       = "data_v2"
COMMENTS_DIR  = os.path.join(OUT_DIR, "comments")

# Chọn video
MAX_SCAN_PER_CHANNEL   = 1000   # quét N upload mới nhất mỗi kênh (~40 unit/kênh)
MIN_COMMENTS           = 100    # bỏ video ít comment
EXCLUDE_SHORTS         = True   # bỏ video <= 60s
MAX_VIDEOS_PER_CHANNEL = 300    # trần mỗi kênh để cân bằng; dưới trần thì lấy hết video đủ điều kiện
TOP_BY_COMMENTS        = 200    # khi vượt trần: N video nhiều comment nhất
RECENT_VIDEOS          = 100    #              + N video gần nhất
MIN_AGE_DAYS           = 7      # video quá mới chưa đủ comment

# Crawl comment
MAX_THREADS_PER_VIDEO = 20000   # giới hạn top-level thread/video (100 thread = 1 unit)
THREAD_ORDER          = "time"  # KHÔNG dùng "relevance": API cắt còn ~10% thread (đã kiểm chứng 872 vs 8,697)
WORKERS               = 8       # số video crawl song song (I/O-bound; 8 là an toàn, >16 dễ dính rateLimit)

# Snapshot
SNAPSHOT_MAX_AGE_DAYS = 14      # chụp stats video đăng trong N ngày gần đây

API = "https://www.googleapis.com/youtube/v3/"


# ─────────────────────────────────────────────────────────────────────
# API CLIENT — xoay vòng key khi hết quota
# ─────────────────────────────────────────────────────────────────────
class AllKeysExhaustedError(Exception):
    pass


class CommentsDisabled(Exception):
    pass


class NotFound(Exception):
    pass


class YT:
    """Client thread-safe: mỗi thread 1 HTTP session; đổi key có lock."""

    def __init__(self, keys):
        if not keys:
            raise SystemExit(f"❌ Không có key nào trong {KEYS_FILE}")
        self.keys = keys
        self.idx = 0
        self.dead = set()
        self.used = {k: 0 for k in keys}
        self.lock = threading.Lock()
        self.local = threading.local()

    @property
    def s(self):
        if not hasattr(self.local, "s"):
            self.local.s = requests.Session()
        return self.local.s

    def _next_key(self, failed_idx, reason):
        with self.lock:
            if failed_idx in self.dead:          # thread khác đã xử lý key này rồi
                if len(self.dead) >= len(self.keys):
                    raise AllKeysExhaustedError("Hết quota tất cả keys")
                return
            self.dead.add(failed_idx)
            print(f"\n🔄 Key #{failed_idx + 1} {reason} (phiên này đã dùng ~{self.used[self.keys[failed_idx]]:,} unit)")
            for j in range(len(self.keys)):
                if j not in self.dead:
                    self.idx = j
                    print(f"   → chuyển sang key #{j + 1}")
                    return
            raise AllKeysExhaustedError("Hết quota tất cả keys")

    def get(self, endpoint, cost=1, **params):
        backoff = 2
        while True:
            idx = self.idx
            if idx in self.dead:
                if len(self.dead) >= len(self.keys):
                    raise AllKeysExhaustedError("Hết quota tất cả keys")
                time.sleep(0.1); continue
            key = self.keys[idx]
            try:
                r = self.s.get(API + endpoint, params={**params, "key": key}, timeout=30)
            except requests.RequestException as e:
                print(f"\n⚠️ Network error: {e} — thử lại sau {backoff}s")
                time.sleep(backoff); backoff = min(backoff * 2, 120)
                continue
            if r.status_code == 200:
                with self.lock:
                    self.used[key] += cost
                return r.json()
            try:
                err = r.json()["error"]
                reason = err["errors"][0].get("reason", "")
                msg = err.get("message", "")
            except Exception:
                reason, msg = "", r.text[:200]
            if reason in ("quotaExceeded", "dailyLimitExceeded"):
                self._next_key(idx, "hết quota"); continue
            if reason == "rateLimitExceeded" or r.status_code in (429, 500, 502, 503, 504):
                time.sleep(backoff); backoff = min(backoff * 2, 120); continue
            if reason == "commentsDisabled" or (r.status_code == 403 and "comment" in msg.lower()):
                raise CommentsDisabled()          # lỗi của video (tắt comment / video riêng tư), không phải của key
            if reason in ("forbidden", "keyInvalid", "accessNotConfigured", "keyExpired"):
                self._next_key(idx, f"lỗi {reason}: {msg[:80]}"); continue
            if r.status_code == 404 or reason in ("videoNotFound", "commentThreadNotFound", "channelNotFound"):
                raise NotFound(reason)
            raise RuntimeError(f"HTTP {r.status_code} {reason}: {msg}")

    def report(self):
        tot = sum(self.used.values())
        print(f"\n📊 Quota đã dùng phiên này: ~{tot:,} unit "
              + " | ".join(f"#{i+1}:{self.used[k]:,}" for i, k in enumerate(self.keys)))


# ─────────────────────────────────────────────────────────────────────
# UTIL
# ─────────────────────────────────────────────────────────────────────
def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, obj):
    """Ghi atomic: ghi file tạm rồi rename — không bao giờ để file hỏng dở dang."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    _safe_replace(tmp, path)


def load_keys():
    with open(KEYS_FILE, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def parse_duration(iso):
    """PT1H2M3S → giây."""
    if not iso or not iso.startswith("P"):
        return 0
    num, total, in_time = "", 0, False
    units = {"H": 3600, "M": 60, "S": 1}
    for ch in iso[1:]:
        if ch == "T":
            in_time = True
        elif ch.isdigit():
            num += ch
        else:
            if ch == "D":
                total += int(num or 0) * 86400
            elif in_time and ch in units:
                total += int(num or 0) * units[ch]
            num = ""
    return total


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


# ─────────────────────────────────────────────────────────────────────
# BƯỚC 1: CHANNELS
# ─────────────────────────────────────────────────────────────────────
def step_channels(yt):
    channels = load_json(CHANNELS_FILE, [])
    out = {}
    for batch in chunks([c["channel_id"] for c in channels], 50):
        resp = yt.get("channels", part="snippet,statistics,contentDetails,brandingSettings,topicDetails,status",
                      id=",".join(batch))
        for it in resp.get("items", []):
            sn, st = it["snippet"], it.get("statistics", {})
            out[it["id"]] = {
                "channel_id":   it["id"],
                "title":        sn.get("title", ""),
                "handle":       sn.get("customUrl", ""),
                "description":  sn.get("description", ""),
                "country":      sn.get("country"),
                "created_at":   sn.get("publishedAt", ""),
                "subscribers":  int(st.get("subscriberCount", 0)),
                "total_views":  int(st.get("viewCount", 0)),
                "video_count":  int(st.get("videoCount", 0)),
                "uploads_playlist": it["contentDetails"]["relatedPlaylists"]["uploads"],
                "keywords":     it.get("brandingSettings", {}).get("channel", {}).get("keywords", ""),
                "topic_categories": it.get("topicDetails", {}).get("topicCategories", []),
                "made_for_kids": it.get("status", {}).get("madeForKids"),
                "default_language": sn.get("defaultLanguage"),
                "thumbnail":    (sn.get("thumbnails", {}).get("high") or {}).get("url"),
                "crawled_at":   now_iso(),
            }
    for c in channels:
        if c["channel_id"] in out:
            out[c["channel_id"]].update(name=c["name"], genre=c.get("genre"))
        else:
            print(f"⚠️ Không lấy được kênh {c['name']} ({c['channel_id']})")
    save_json(os.path.join(OUT_DIR, "channels.json"), out)
    print(f"✅ {len(out)} kênh → {OUT_DIR}/channels.json")
    return out


# ─────────────────────────────────────────────────────────────────────
# BƯỚC 2: VIDEOS (quét + chọn)
# ─────────────────────────────────────────────────────────────────────
def _video_record(it, channel_name):
    sn, st, cd = it["snippet"], it.get("statistics", {}), it.get("contentDetails", {})
    return {
        "video_id":      it["id"],
        "channel_id":    sn.get("channelId"),
        "channel":       channel_name,
        "title":         sn.get("title", ""),
        "description":   sn.get("description", "")[:2000],
        "tags":          sn.get("tags", []),
        "category_id":   sn.get("categoryId"),
        "published_at":  sn.get("publishedAt", ""),
        "duration_s":    parse_duration(cd.get("duration")),
        "definition":    cd.get("definition"),
        "live":          sn.get("liveBroadcastContent"),
        "was_live":      "liveStreamingDetails" in it,
        "views":         int(st.get("viewCount", 0)),
        "likes":         int(st.get("likeCount", 0)),
        "comments":      int(st.get("commentCount", 0)) if "commentCount" in st else None,
        "topic_categories": it.get("topicDetails", {}).get("topicCategories", []),
        "made_for_kids": it.get("status", {}).get("madeForKids"),
        "privacy":       it.get("status", {}).get("privacyStatus"),
        "default_language":       sn.get("defaultLanguage"),
        "default_audio_language": sn.get("defaultAudioLanguage"),
        "thumbnail":     (sn.get("thumbnails", {}).get("high") or {}).get("url"),
        "live_actual_start": it.get("liveStreamingDetails", {}).get("actualStartTime"),
        "live_actual_end":   it.get("liveStreamingDetails", {}).get("actualEndTime"),
        "stats_at":      now_iso(),
    }


def fetch_videos_meta(yt, video_ids, channel_name):
    out = []
    for batch in chunks(video_ids, 50):
        resp = yt.get("videos", part="snippet,statistics,contentDetails,topicDetails,liveStreamingDetails,status",
                      id=",".join(batch))
        out += [_video_record(it, channel_name) for it in resp.get("items", [])]
    return out


def list_uploads(yt, playlist_id, limit):
    ids, token = [], None
    while len(ids) < limit:
        try:
            resp = yt.get("playlistItems", part="contentDetails", playlistId=playlist_id,
                          maxResults=50, pageToken=token)
        except NotFound:
            break
        ids += [i["contentDetails"]["videoId"] for i in resp.get("items", [])]
        token = resp.get("nextPageToken")
        if not token:
            break
    return ids[:limit]


def select_videos(vids):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=MIN_AGE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ok = [v for v in vids
          if v["comments"] is not None and v["comments"] >= MIN_COMMENTS
          and v["live"] == "none"
          and not (EXCLUDE_SHORTS and v["duration_s"] <= 60)
          and v["published_at"] <= cutoff]
    if len(ok) <= MAX_VIDEOS_PER_CHANNEL:
        return [{**v, "selected_by": "all_eligible"} for v in ok]
    by_cmt = sorted(ok, key=lambda v: -v["comments"])
    recent = sorted(ok, key=lambda v: v["published_at"], reverse=True)[:RECENT_VIDEOS]
    picked, seen = [], set()
    for tag, group in (("top_comments", by_cmt[:TOP_BY_COMMENTS]), ("recent", recent),
                       ("top_comments", by_cmt[TOP_BY_COMMENTS:])):   # lấp chỗ trống nếu top & recent trùng nhau
        for v in group:
            if len(picked) >= MAX_VIDEOS_PER_CHANNEL:
                break
            if v["video_id"] not in seen:
                seen.add(v["video_id"])
                picked.append({**v, "selected_by": tag})
    return picked


def step_videos(yt):
    chans = load_json(os.path.join(OUT_DIR, "channels.json"), None) or step_channels(yt)
    videos_path = os.path.join(OUT_DIR, "videos.json")
    state_path = os.path.join(OUT_DIR, "scan_state.json")
    videos = load_json(videos_path, {})          # video_id → metadata (tất cả video đã quét)
    state = load_json(state_path, {})            # channel_id → độ sâu đã quét
    for c in chans.values():
        if state.get(c["channel_id"], 0) >= MAX_SCAN_PER_CHANNEL:
            print(f"⏭️  {c['name']}: đã quét"); continue
        ids = list_uploads(yt, c["uploads_playlist"], MAX_SCAN_PER_CHANNEL)
        meta = fetch_videos_meta(yt, ids, c["name"])
        for v in meta:
            videos[v["video_id"]] = v
        state[c["channel_id"]] = MAX_SCAN_PER_CHANNEL
        save_json(videos_path, videos)
        save_json(state_path, state)
        print(f"📡 {c['name'][:30]:<30} quét {len(meta):>4} video")

    selected = []
    by_ch = {}
    for v in videos.values():
        by_ch.setdefault(v["channel_id"], []).append(v)
    for ch_id, vids in by_ch.items():
        if ch_id in chans:
            selected += select_videos(vids)
    save_json(os.path.join(OUT_DIR, "selected_videos.json"), selected)
    print(f"\n✅ Đã quét {len(videos):,} video, chọn {len(selected):,} video để crawl comment")
    step_plan()


# ─────────────────────────────────────────────────────────────────────
# PLAN — ước tính quota (không gọi API)
# ─────────────────────────────────────────────────────────────────────
def step_plan():
    selected = load_json(os.path.join(OUT_DIR, "selected_videos.json"), [])
    done = set(f[:-5] for f in os.listdir(COMMENTS_DIR)) if os.path.isdir(COMMENTS_DIR) else set()
    per_ch = {}
    est_units = 0
    for v in selected:
        d = per_ch.setdefault(v["channel"], [0, 0, 0])
        d[0] += 1; d[1] += v["comments"] or 0; d[2] += v["video_id"] in done
        if v["video_id"] not in done:
            # số đo thực tế (90 video đầu): ~12 unit / 1.000 bản ghi, lấy được ~86% commentCount
            cc = v["comments"] or 0
            est_units += max(1, math.ceil(cc * 0.86 * 12 / 1000))
    print(f"\n{'Kênh':<32}{'Video':>6}{'Σ comment (YT)':>16}{'Đã crawl':>10}")
    print("-" * 64)
    for ch, (n, cc, d) in sorted(per_ch.items(), key=lambda x: -x[1][1]):
        print(f"{ch[:31]:<32}{n:>6}{cc:>16,}{d:>10}")
    total_cc = sum(x[1] for x in per_ch.values())
    print("-" * 64)
    print(f"{'TỔNG':<32}{len(selected):>6}{total_cc:>16,}{len(done & {v['video_id'] for v in selected}):>10}")
    n_keys = len(load_keys())
    print(f"\n🔮 Ước tính còn ~{est_units:,} unit ≈ {est_units / (10_000 * n_keys):.1f} ngày với {n_keys} key "
          f"(10k unit/key/ngày, reset ~14-15h giờ VN)")


# ─────────────────────────────────────────────────────────────────────
# BƯỚC 3: COMMENTS
# ─────────────────────────────────────────────────────────────────────
def _comment(snippet_item, video_id, parent_id=None):
    s = snippet_item["snippet"]
    d = {
        "author":            s.get("authorDisplayName", ""),
        "author_channel_id": (s.get("authorChannelId") or {}).get("value"),
        "text":              s.get("textDisplay", ""),
        "like_count":        s.get("likeCount", 0),
        "published_at":      s.get("publishedAt", ""),
        "updated_at":        s.get("updatedAt", ""),
    }
    if parent_id:
        return {"reply_id": snippet_item["id"], "parent_id": parent_id, **d}
    return {"comment_id": snippet_item["id"], "video_id": video_id, **d}


def fetch_all_replies(yt, parent_id):
    replies, token = [], None
    while True:
        try:
            resp = yt.get("comments", part="snippet", parentId=parent_id, maxResults=100,
                          pageToken=token, textFormat="plainText")
        except NotFound:
            break
        replies += [_comment(it, None, parent_id) for it in resp.get("items", [])]
        token = resp.get("nextPageToken")
        if not token:
            return replies
    return replies


def crawl_video(yt, v):
    threads, token, extra_calls = [], None, 0
    while len(threads) < MAX_THREADS_PER_VIDEO:
        resp = yt.get("commentThreads", part="snippet,replies", videoId=v["video_id"], maxResults=100,
                      pageToken=token, textFormat="plainText", order=THREAD_ORDER)
        for th in resp.get("items", []):
            top = th["snippet"]["topLevelComment"]
            n_rep = th["snippet"].get("totalReplyCount", 0)
            node = _comment(top, v["video_id"])
            node.update(channel_id=v["channel_id"], reply_count=n_rep)
            inline = th.get("replies", {}).get("comments", [])
            if n_rep == 0:
                node["replies"] = []
            elif len(inline) >= n_rep:          # API trả kèm tối đa 5 reply → đủ thì khỏi gọi thêm
                node["replies"] = [_comment(r, None, top["id"]) for r in inline]
            else:
                node["replies"] = fetch_all_replies(yt, top["id"])
                extra_calls += 1
            threads.append(node)
        token = resp.get("nextPageToken")
        if not token:
            break
    return threads[:MAX_THREADS_PER_VIDEO]


def step_comments(yt, limit=None):
    os.makedirs(COMMENTS_DIR, exist_ok=True)
    selected = load_json(os.path.join(OUT_DIR, "selected_videos.json"), None)
    if selected is None:
        raise SystemExit("❌ Chưa có selected_videos.json — chạy `python crawl_v2.py videos` trước")
    # Xen kẽ các kênh để nếu dừng giữa chừng thì kênh nào cũng có dữ liệu
    # Ưu tiên video MỚI ĐĂNG (selected_by='recent', rồi theo ngày đăng giảm dần): mô hình dự đoán tương tác 30 ngày
    # tới nên cần hoạt động gần đây; đợt đầu đã crawl gần hết 'top_comments' (phần lớn là video cũ).
    by_ch = {}
    for v in selected:
        if not os.path.exists(os.path.join(COMMENTS_DIR, v["video_id"] + ".json")):
            by_ch.setdefault(v["channel_id"], []).append(v)
    queues = [sorted(sorted(vs, key=lambda x: x.get("published_at") or "", reverse=True),
                     key=lambda x: x["selected_by"] != "recent") for vs in by_ch.values()]
    todo = [q[i] for i in range(max(map(len, queues), default=0)) for q in queues if i < len(q)]
    print(f"🚀 {len(selected) - len(todo)}/{len(selected)} video đã xong, còn {len(todo)}")
    if limit:
        todo = todo[:limit]

    stop = threading.Event()
    counter = {"done": 0, "records": 0}
    t0 = time.time()

    def work(v):
        if stop.is_set():
            return
        status = "ok"
        try:
            threads = crawl_video(yt, v)
        except CommentsDisabled:
            threads, status = [], "comments_disabled"
        except NotFound:
            threads, status = [], "not_found"
        if stop.is_set():                  # hết quota giữa chừng → có thể thiếu trang, không lưu
            return
        save_json(os.path.join(COMMENTS_DIR, v["video_id"] + ".json"), {
            "video_id": v["video_id"], "channel_id": v["channel_id"], "status": status,
            "crawled_at": now_iso(), "thread_order": THREAD_ORDER,
            "max_threads": MAX_THREADS_PER_VIDEO, "threads": threads,
        })
        n = len(threads) + sum(len(t["replies"]) for t in threads)
        with yt.lock:
            counter["done"] += 1; counter["records"] += n
            el = time.time() - t0
            print(f"[{counter['done']}/{len(todo)}] {v['channel'][:20]:<20} {v['video_id']} "
                  f"{n:>7,} bản ghi {'' if status == 'ok' else '🚫 ' + status} | "
                  f"tổng {counter['records']:,} | {counter['records'] / el * 60:,.0f} bản ghi/phút | "
                  f"~{sum(yt.used.values()):,} unit", flush=True)

    print(f"⚙️  {WORKERS} luồng song song")
    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futures = [ex.submit(work, v) for v in todo]
            for f in as_completed(futures):
                try:
                    f.result()
                except AllKeysExhaustedError:
                    if not stop.is_set():
                        stop.set()
                        print("\n🚨 Hết quota tất cả key — dừng. Chạy lại sau khi quota reset (~14-15h giờ VN).")
                        for other in futures:
                            other.cancel()
                except Exception as e:
                    print(f"⚠️ Lỗi: {e}")
    except KeyboardInterrupt:
        stop.set()
        print("\n🛑 Dừng. Video đang dở sẽ được crawl lại lần sau.")
    finally:
        yt.report()


# ─────────────────────────────────────────────────────────────────────
# SNAPSHOT — stats video mới đăng theo thời gian (cho bài toán dự đoán viral)
# ─────────────────────────────────────────────────────────────────────
def step_snapshot(yt):
    chans = load_json(os.path.join(OUT_DIR, "channels.json"), None) or step_channels(yt)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=SNAPSHOT_MAX_AGE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ts = now_iso()
    n = 0
    with open(os.path.join(OUT_DIR, "snapshots.jsonl"), "a", encoding="utf-8") as f:
        for c in chans.values():
            ids = list_uploads(yt, c["uploads_playlist"], 50)     # 1 unit
            for v in fetch_videos_meta(yt, ids, c["name"]):       # 1 unit
                if v["published_at"] >= cutoff:
                    f.write(json.dumps({"snapshot_at": ts, "video_id": v["video_id"],
                                        "channel_id": v["channel_id"], "published_at": v["published_at"],
                                        "duration_s": v["duration_s"], "live": v["live"],
                                        "views": v["views"], "likes": v["likes"],
                                        "comments": v["comments"]}, ensure_ascii=False) + "\n")
                    n += 1
    print(f"✅ Snapshot {ts}: {n} video mới → {OUT_DIR}/snapshots.jsonl")
    yt.report()


# ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd == "plan":
        step_plan(); sys.exit()
    yt = YT(load_keys())
    if cmd == "channels":
        step_channels(yt)
    elif cmd == "videos":
        step_videos(yt)
    elif cmd == "comments":
        lim = next((int(a.split("=")[1]) for a in sys.argv[2:] if a.startswith("--limit=")), None)
        step_comments(yt, lim)
    elif cmd == "snapshot":
        step_snapshot(yt)
    elif cmd == "all":
        step_channels(yt); step_videos(yt); step_comments(yt)
    else:
        print(__doc__)

"""Client YouTube Data API v3 dùng chung (tách từ crawl_v2.py để crawl_music.py chạy độc lập).

- Xoay key khi hết quota (api_keys.txt, mỗi dòng 1 key), thread-safe, backoff khi rate-limit / lỗi mạng.
- Ghi JSON atomic, chịu được Google Drive khoá file vừa ghi (WinError 32).
- crawl_comments(): comment + reply, order=time (mới → cũ), DỪNG khi gặp thread cũ hơn `since`.
"""
import json
import os
import threading
import time
from datetime import datetime, timezone

import requests

KEYS_FILE = "api_keys.txt"
API = "https://www.googleapis.com/youtube/v3/"
THREAD_ORDER = "time"          # KHÔNG dùng "relevance": API cắt còn ~10% thread


class AllKeysExhaustedError(Exception):
    pass


class CommentsDisabled(Exception):
    pass


class NotFound(Exception):
    pass


# ─────────────────────────── TIỆN ÍCH ───────────────────────────
def _safe_replace(src, dst, tries=60):
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(min(0.2 * (i + 1), 2.0))
    os.replace(src, dst)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    _safe_replace(tmp, path)


def load_keys(path=KEYS_FILE):
    with open(path, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def chunks(lst, n):
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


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


# ─────────────────────────── CLIENT ───────────────────────────
class YT:
    """Client thread-safe: mỗi thread 1 HTTP session; đổi key có lock."""

    def __init__(self, keys):
        if not keys:
            raise SystemExit(f"❌ Không có key nào trong {KEYS_FILE}")
        self.keys, self.idx, self.dead = keys, 0, set()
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
            if failed_idx in self.dead:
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
        params = {k: v for k, v in params.items() if v is not None}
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
                raise CommentsDisabled()
            if reason in ("forbidden", "keyInvalid", "accessNotConfigured", "keyExpired"):
                self._next_key(idx, f"lỗi {reason}: {msg[:80]}"); continue
            if r.status_code == 404 or reason in ("videoNotFound", "commentThreadNotFound", "channelNotFound",
                                                  "playlistNotFound"):
                raise NotFound(reason)
            raise RuntimeError(f"HTTP {r.status_code} {reason}: {msg}")

    def report(self):
        tot = sum(self.used.values())
        print(f"\n📊 Quota đã dùng phiên này: ~{tot:,} unit "
              + " | ".join(f"#{i + 1}:{self.used[k]:,}" for i, k in enumerate(self.keys)))


# ─────────────────────────── VIDEO ───────────────────────────
def _video_record(it):
    sn, st, cd = it["snippet"], it.get("statistics", {}), it.get("contentDetails", {})
    return {
        "video_id": it["id"], "channel_id": sn.get("channelId"), "channel": sn.get("channelTitle"),
        "title": sn.get("title", ""), "description": sn.get("description", "")[:2000], "tags": sn.get("tags", []),
        "category_id": sn.get("categoryId"), "published_at": sn.get("publishedAt", ""),
        "duration_s": parse_duration(cd.get("duration")), "definition": cd.get("definition"),
        "live": sn.get("liveBroadcastContent"), "was_live": "liveStreamingDetails" in it,
        "views": int(st.get("viewCount", 0)),
        "likes": int(st["likeCount"]) if "likeCount" in st else None,          # None = chủ kênh ẩn like
        "comments": int(st["commentCount"]) if "commentCount" in st else None,  # None = tắt comment
        "topic_categories": it.get("topicDetails", {}).get("topicCategories", []),
        "made_for_kids": it.get("status", {}).get("madeForKids"), "privacy": it.get("status", {}).get("privacyStatus"),
        "default_language": sn.get("defaultLanguage"), "default_audio_language": sn.get("defaultAudioLanguage"),
        "thumbnail": (sn.get("thumbnails", {}).get("high") or {}).get("url"),
        "stats_at": now_iso(),
    }


def fetch_videos_meta(yt, video_ids):
    out = []
    for batch in chunks(list(video_ids), 50):
        resp = yt.get("videos", part="snippet,statistics,contentDetails,topicDetails,liveStreamingDetails,status",
                      id=",".join(batch))
        out += [_video_record(it) for it in resp.get("items", [])]
    return out


def list_uploads(yt, playlist_id, limit):
    """id video mới nhất → cũ của playlist uploads (1 unit / 50 video)."""
    ids, token = [], None
    while len(ids) < limit:
        try:
            resp = yt.get("playlistItems", part="contentDetails", playlistId=playlist_id, maxResults=50,
                          pageToken=token)
        except NotFound:
            break
        ids += [i["contentDetails"]["videoId"] for i in resp.get("items", [])]
        token = resp.get("nextPageToken")
        if not token:
            break
    return ids[:limit]


# ─────────────────────────── COMMENT ───────────────────────────
def _comment(item, video_id, parent_id=None):
    s = item["snippet"]
    d = {"author": s.get("authorDisplayName", ""), "author_channel_id": (s.get("authorChannelId") or {}).get("value"),
         "text": s.get("textDisplay", ""), "like_count": s.get("likeCount", 0),
         "published_at": s.get("publishedAt", ""), "updated_at": s.get("updatedAt", "")}
    if parent_id:
        return {"reply_id": item["id"], "parent_id": parent_id, **d}
    return {"comment_id": item["id"], "video_id": video_id, **d}


def fetch_all_replies(yt, parent_id):
    replies, token = [], None
    while True:
        try:
            resp = yt.get("comments", part="snippet", parentId=parent_id, maxResults=100, pageToken=token,
                          textFormat="plainText")
        except NotFound:
            return replies
        replies += [_comment(it, None, parent_id) for it in resp.get("items", [])]
        token = resp.get("nextPageToken")
        if not token:
            return replies


def crawl_comments(yt, video_id, channel_id, since=None, max_threads=0, with_replies=True):
    """Thread comment (kèm reply) từ MỚI → CŨ. since (ISO 'YYYY-MM-DDTHH:MM:SSZ'): bỏ thread đăng trước mốc và DỪNG
    phân trang khi trang hiện tại đã chạm mốc (order=time sắp theo thời gian đăng thread) → tiết kiệm quota cho MV cũ
    hàng trăm nghìn comment. max_threads=0: không giới hạn.
    Lưu ý: reply MỚI trên thread CŨ (trước mốc) sẽ không được lấy."""
    threads, token = [], None
    while True:
        resp = yt.get("commentThreads", part="snippet,replies" if with_replies else "snippet", videoId=video_id,
                      maxResults=100, pageToken=token, textFormat="plainText", order=THREAD_ORDER)
        reached = False
        for th in resp.get("items", []):
            top = th["snippet"]["topLevelComment"]
            if since and top["snippet"].get("publishedAt", "") < since:
                reached = True
                continue
            n_rep = th["snippet"].get("totalReplyCount", 0)
            node = _comment(top, video_id)
            node.update(channel_id=channel_id, reply_count=n_rep)
            inline = th.get("replies", {}).get("comments", [])
            if not with_replies or n_rep == 0:              # vẫn giữ reply_count (số reply) làm đặc trưng
                node["replies"] = []
            elif len(inline) >= n_rep:                      # API trả kèm tối đa 5 reply
                node["replies"] = [_comment(r, None, top["id"]) for r in inline]
            else:
                node["replies"] = fetch_all_replies(yt, top["id"])
            threads.append(node)
        token = resp.get("nextPageToken")
        if not token or reached or (max_threads and len(threads) >= max_threads):
            break
    return threads[:max_threads] if max_threads else threads

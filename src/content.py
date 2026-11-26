"""
Đặc trưng nội dung đa phương thức cho VIDEO (đề tài 1) — tính TĂNG DẦN, chỉ lưu vector (không lưu ảnh).
  thumbnail → CLIP ViT-B/32 (LAION-2B, đóng băng) → 512d
  tiêu đề   → paraphrase-multilingual-MiniLM-L12-v2 (đóng băng, hỗ trợ tiếng Việt) → 384d
Lưu: work/video_emb.npz (ids, clip float16, text float16, ok)
"""
import io
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from .paths import WORK

CLIP_MODEL, CLIP_PRETRAINED = "ViT-B-32", "laion2b_s34b_b79k"
TEXT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMB_PATH = os.path.join(WORK, "video_emb.npz")


def _fetch(url, session):
    from PIL import Image
    for _ in range(3):
        try:
            r = session.get(url, timeout=15)
            if r.status_code == 200 and len(r.content) > 1000:
                return Image.open(io.BytesIO(r.content)).convert("RGB")
            if r.status_code == 404:
                return None
        except Exception:
            pass
    return None


def embed_videos(video_ids, videos, device="cpu", batch=256, workers=64, log=print):
    """Tính embedding cho video CHƯA có trong work/video_emb.npz. Trả về dict ids → (clip, text, ok)."""
    import requests
    import torch
    old = dict(np.load(EMB_PATH, allow_pickle=True)) if os.path.exists(EMB_PATH) else None
    have = set(old["ids"].tolist()) if old is not None else set()
    todo = [v for v in video_ids if v not in have]
    log(f"🖼️  embedding: đã có {len(have):,}, cần tính {len(todo):,} video")
    if todo:
        import open_clip
        from sentence_transformers import SentenceTransformer
        clip, _, prep = open_clip.create_model_and_transforms(CLIP_MODEL, pretrained=CLIP_PRETRAINED, device=device)
        clip.eval()
        st = SentenceTransformer(TEXT_MODEL, device=device)
        meta = videos.set_index("video_id").reindex(todo)
        titles = meta["title"].fillna("").tolist()
        T = st.encode(titles, batch_size=512, normalize_embeddings=True, show_progress_bar=False).astype(np.float16)
        s = requests.Session()
        s.mount("https://", requests.adapters.HTTPAdapter(pool_connections=workers, pool_maxsize=workers))
        C = np.zeros((len(todo), 512), np.float16)
        ok = np.zeros(len(todo), bool)
        for b0 in range(0, len(todo), 2048):
            ids = todo[b0:b0 + 2048]
            with ThreadPoolExecutor(workers) as ex:
                imgs = list(ex.map(lambda v: _fetch(f"https://i.ytimg.com/vi/{v}/mqdefault.jpg", s), ids))
            good = [k for k, im in enumerate(imgs) if im is not None]
            for g0 in range(0, len(good), batch):
                gk = good[g0:g0 + batch]
                x = torch.stack([prep(imgs[k]) for k in gk]).to(device)
                with torch.no_grad():
                    f = torch.nn.functional.normalize(clip.encode_image(x).float(), dim=-1).cpu().numpy()
                C[[b0 + k for k in gk]] = f.astype(np.float16)
                ok[[b0 + k for k in gk]] = True
            log(f"   … {min(b0 + 2048, len(todo)):,}/{len(todo):,} thumbnail ({ok[:b0 + 2048].sum():,} OK)")
        new = {"ids": np.array(todo), "clip": C, "text": T, "ok": ok}
        merged = new if old is None else {k: np.concatenate([old[k], new[k]]) for k in new}
        os.makedirs(WORK, exist_ok=True)
        np.savez(EMB_PATH, **merged)
    d = np.load(EMB_PATH, allow_pickle=True)
    return {k: d[k] for k in ("ids", "clip", "text", "ok")}


def video_item_features(data, emb, top_categories=12):
    """Đặc trưng item cho đề tài 1: [CLIP 512 | MiniLM 384 | metadata tĩnh] — chuẩn hoá z-score.
    Metadata tĩnh: log thời lượng, Short?, từng livestream?, made-for-kids, category. (Tuổi video là đặc trưng ĐỘNG theo
    T_ref của từng đồ thị → nằm trong recsys_data.item_dynamics, không để ở đây.)"""
    pos = pd.Series(np.arange(len(emb["ids"])), index=emb["ids"])
    idx = pos.reindex(data.item_ids).values
    has = ~np.isnan(idx)
    idx = np.nan_to_num(idx).astype(int)
    clip = np.where(has[:, None] & emb["ok"][idx][:, None], emb["clip"][idx].astype(np.float32), 0.0)
    text = np.where(has[:, None], emb["text"][idx].astype(np.float32), 0.0)
    m = data.item_meta
    num = np.stack([np.log1p(m["duration_s"].fillna(0).values), (m["duration_s"].fillna(0) <= 60).astype(float).values,
                    m["was_live"].fillna(False).astype(float).values, m["made_for_kids"].fillna(False).astype(float).values,
                    clip.any(1).astype(float)], axis=1)
    cats = m["category_id"].fillna("na").astype(str)
    top = cats.value_counts().index[:top_categories]
    oh = pd.get_dummies(cats.where(cats.isin(top), "other")).values.astype(float)
    X = np.concatenate([clip, text, num, oh], axis=1)
    X = (X - X.mean(0)) / (X.std(0) + 1e-6)
    return X.astype(np.float32)

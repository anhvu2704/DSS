"""Đường dẫn project — giống nhau trên máy (G:\\My Drive\\BIGGDATA) và Colab (/content/drive/MyDrive/BIGGDATA)."""
import os

ROOT = os.environ.get("BIGGDATA_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data_v2")              # dữ liệu crawl (crawl_v2.py)
WORK = os.path.join(ROOT, "work")                 # dataset đã xử lý (parquet, embedding)
OUT = os.environ.get("BIGGDATA_OUT") or os.path.join(ROOT, "outputs")   # biểu đồ, bảng kết quả (BIGGDATA_OUT: đổi chỗ khi chạy thử)


def out_dir(*parts):
    p = os.path.join(OUT, *parts)
    os.makedirs(p, exist_ok=True)
    return p


def work_path(*parts):
    p = os.path.join(WORK, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p

"""Chạy TOÀN BỘ crawl nhạc theo thứ tự, dừng khi hết quota tất cả key. Chạy lại hằng ngày (sau ~15h VN) để tiếp tục:
mọi bước đều resume (bước nào xong rồi thì gần như không tốn quota).

    python -u run_music_crawl.py            # log → data_music/logs/run_<thời gian>.log
"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
STEPS = [
    ["seed", "--pages=2"],                         # tìm nghệ sĩ: 12 thể loại × 23 truy vấn × 2 trang
    ["channels"],
    ["expand", "--per-channel=50"],                # quét nông mọi kênh
    ["artists"],                                   # chọn nghệ sĩ cân bằng thể loại (không gọi API)
    ["expand", "--per-channel=1000", "--selected"],  # quét sâu nghệ sĩ đã chọn (mọi năm đăng)
    ["reclassify"],
    ["snapshot"],                                  # view/like/comment hôm nay (rẻ)
    ["comments"],                                  # tốn quota nhất
    ["playlists", "--users=300"],
    ["report"],
]
EXHAUSTED = ("Hết quota tất cả keys", "hết quota — chạy lại", "AllKeysExhaustedError")

os.makedirs(os.path.join("data_music", "logs"), exist_ok=True)
log_path = os.path.join("data_music", "logs", f"run_{time.strftime('%Y%m%d_%H%M%S')}.log")
env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
t0 = time.time()
with open(log_path, "a", encoding="utf-8") as log:
    def out(s):
        print(s, flush=True); log.write(s + "\n"); log.flush()

    for step in STEPS:
        out(f"\n════ {time.strftime('%H:%M:%S')} ▶ crawl_music.py {' '.join(step)}")
        p = subprocess.Popen([sys.executable, "-u", "crawl_music.py", *step], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env)
        exhausted = False
        for line in p.stdout:
            line = line.rstrip()
            out(line)
            exhausted |= any(k in line for k in EXHAUSTED)
        p.wait()
        if exhausted:
            out(f"\n🛑 HẾT QUOTA tất cả key ở bước '{step[0]}' — dừng. Chạy lại sau khi quota reset (~14–15h VN).")
            break
        if p.returncode != 0:
            out(f"\n❌ bước '{step[0]}' lỗi (mã {p.returncode}) — dừng để kiểm tra.")
            break
    out(f"\n⏱ tổng {(time.time() - t0) / 60:.1f} phút | log: {log_path}")

"""把装配好的 聊天助手 文件夹打成 zip（模型 blobs 直接存储，其余压缩）"""
import os
import time
import zipfile

SRC = r"E:\uv\projects\app_build\dist\聊天助手"
OUT = r"E:\uv\projects\app_build\dist\聊天助手_win64.zip"
ROOT = "聊天助手"

files = []
for dirpath, dirnames, filenames in os.walk(SRC):
    dirnames.sort()
    for fn in sorted(filenames):
        full = os.path.join(dirpath, fn)
        rel = os.path.relpath(full, SRC)
        files.append((full, os.path.join(ROOT, rel)))

total = sum(os.path.getsize(f) for f, _ in files)
print(f"共 {len(files)} 个文件，{total / 2**30:.2f} GB", flush=True)

done = 0
t0 = time.time()
last_report = 0.0
with zipfile.ZipFile(OUT, "w", allowZip64=True) as z:
    for full, arc in files:
        parts = full.split(os.sep)
        stored = "blobs" in parts or full.lower().endswith(".log")
        z.write(full, arc, compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
        done += os.path.getsize(full)
        now = time.time()
        if now - last_report >= 20:
            last_report = now
            print(f"进度 {done / 2**30:.2f}/{total / 2**30:.2f} GB  ({done / total * 100:.0f}%)  用时 {now - t0:.0f}s", flush=True)

print(f"完成: {OUT}")
print(f"压缩包大小: {os.path.getsize(OUT) / 2**30:.2f} GB, 总用时 {time.time() - t0:.0f}s")

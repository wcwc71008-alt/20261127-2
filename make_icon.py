"""生成应用图标：蓝色圆角方块 + 白色对话气泡"""
from PIL import Image, ImageDraw

SIZE = 256
img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角蓝底
d.rounded_rectangle([8, 8, SIZE - 8, SIZE - 8], radius=56, fill=(47, 111, 228, 255))

# 白色对话气泡（圆角矩形 + 左下小尾巴）
d.rounded_rectangle([52, 64, 204, 172], radius=28, fill=(255, 255, 255, 255))
d.polygon([(88, 168), (108, 168), (86, 204)], fill=(255, 255, 255, 255))

# 气泡里三个蓝点
for cx in (100, 128, 156):
    d.ellipse([cx - 11, 118 - 11, cx + 11, 118 + 11], fill=(47, 111, 228, 255))

img.save("app.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("app.ico OK")

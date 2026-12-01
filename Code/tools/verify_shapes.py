# ============================================================
# 역할 : shapes/r2r_print_2d.json 의 핫스팟 좌표를 배경 도면 위에 그려
#        위치가 맞는지 눈으로 확인한다. (좌표를 손보면 다시 실행)
# 입력 : shapes/r2r_print_2d.json, config/line.yaml, cache/shapes/slide1_bg.png
# 출력 : outputs/verify_shapes.png
# ============================================================
import os, json
import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = r"c:\Users\KIMM\research\myDT"

with open(os.path.join(ROOT, "shapes", "r2r_print_2d.json"), encoding="utf-8") as f:
    shp = json.load(f)
with open(os.path.join(ROOT, "config", "line.yaml"), encoding="utf-8") as f:
    line = yaml.safe_load(f)
names = {e["id"]: e["name"] for e in line["elements"]}

img = Image.open(os.path.join(ROOT, shp["background"]["path"].replace("/", os.sep)))
W, H = img.size
print(f"[1] 배경 {W}x{H}px / json 선언 "
      f"{shp['background']['width']}x{shp['background']['height']} "
      f"-> {'일치' if (W, H) == (shp['background']['width'], shp['background']['height']) else '불일치!'}")

fig, ax = plt.subplots(figsize=(W / 100, H / 100), dpi=100)
ax.imshow(img)
for h in shp["hotspots"]:
    on = h["enabled"]
    c = "#e8112d" if on else "#8a8a8a"
    ax.add_patch(plt.Circle((h["x"], h["y"]), h["r"], fill=False, ec=c, lw=2.2 if on else 1.0,
                            ls="-" if on else "--"))
    ax.text(h["x"], h["y"] - h["r"] - 6, names.get(h["element_id"], h["element_id"]),
            color=c, fontsize=8 if on else 6, ha="center",
            fontweight="bold" if on else "normal")
    print(f"    {'[v1]' if on else '[보류]':<6} {h['element_id']:<16} ({h['x']},{h['y']}) r={h['r']}")
ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
out = os.path.join(ROOT, "outputs", "verify_shapes.png")
fig.savefig(out, bbox_inches="tight", dpi=120); plt.close(fig)
print(f"[2] 확인 그림 -> {out}")

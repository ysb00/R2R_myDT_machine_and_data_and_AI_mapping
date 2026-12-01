# ============================================================
# 역할 : 2D_components.pptx 에서 (1) 배경 도면 이미지 (2) 요소 라벨/지시선의
#        슬라이드 좌표를 추출하고, 배경 이미지 픽셀 좌표로 환산한다.
#        pptx 도형이 그룹(grpSp) 안에 있으므로 그룹 변환을 재귀로 적용한다.
# 입력 : Machine_information_R2R_printing/2D figures/2D_components.pptx   (비공개)
# 출력 : cache/shapes/slide{n}_bg.png        배경 이미지 (비공개, gitignore)
#        cache/shapes/slide{n}_labels.csv    라벨/지시선 픽셀 좌표 표
#        outputs/hotspot_overlay_slide{n}.png 검증용 오버레이 그림
# 주의 : 원본 pptx 는 읽기만 한다.
# ============================================================
import os, csv, zipfile
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = r"c:\Users\KIMM\research\myDT"
PPTX = os.path.join(ROOT, "Machine_information_R2R_printing", "2D figures", "2D_components.pptx")
CACHE = os.path.join(ROOT, "cache", "shapes")
OUTDIR = os.path.join(ROOT, "outputs")
os.makedirs(CACHE, exist_ok=True)
os.makedirs(OUTDIR, exist_ok=True)

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

z = zipfile.ZipFile(PPTX)


# --- 반복 작업이라 함수로 묶음: 변환 1개를 좌표에 적용 -------------
def apply(tf, x, y):
    # tf = (ox, oy, sx, sy, cx0, cy0);  slide = o + (child - c0) * s
    ox, oy, sx, sy, cx0, cy0 = tf
    return ox + (x - cx0) * sx, oy + (y - cy0) * sy


def read_xfrm(node):
    # a:xfrm 에서 off/ext/chOff/chExt/flip 를 읽는다. 없으면 None.
    if node is None:
        return None
    off, ext = node.find("a:off", NS), node.find("a:ext", NS)
    if off is None or ext is None:
        return None
    d = {
        "x": int(off.get("x")), "y": int(off.get("y")),
        "cx": int(ext.get("cx")), "cy": int(ext.get("cy")),
        "flipH": node.get("flipH") == "1", "flipV": node.get("flipV") == "1",
    }
    cho, che = node.find("a:chOff", NS), node.find("a:chExt", NS)
    if cho is not None and che is not None:
        d.update(chx=int(cho.get("x")), chy=int(cho.get("y")),
                 chcx=int(che.get("cx")), chcy=int(che.get("cy")))
    return d


def walk(tree_node, tf, out):
    # 도형 트리를 재귀로 돌며 sp / cxnSp / pic 를 슬라이드 좌표로 기록
    for ch in tree_node:
        tag = ch.tag.split("}")[1]

        if tag == "grpSp":
            gx = read_xfrm(ch.find("p:grpSpPr/a:xfrm", NS))
            if gx is None or not gx.get("chcx"):
                walk(ch, tf, out)          # 변환 정보 없으면 부모 변환 그대로
                continue
            ox, oy = apply(tf, gx["x"], gx["y"])
            sx = (gx["cx"] * tf[2]) / gx["chcx"]
            sy = (gx["cy"] * tf[3]) / gx["chcy"]
            walk(ch, (ox, oy, sx, sy, gx["chx"], gx["chy"]), out)
            continue

        if tag not in ("sp", "cxnSp", "pic"):
            continue
        xf = read_xfrm(ch.find("p:spPr/a:xfrm", NS))
        if xf is None:
            continue
        x0, y0 = apply(tf, xf["x"], xf["y"])
        x1, y1 = apply(tf, xf["x"] + xf["cx"], xf["y"] + xf["cy"])
        text = " ".join(t.text or "" for t in ch.iter(f"{{{NS['a']}}}t")).strip()
        blip = ch.find("p:blipFill/a:blip", NS)
        out.append({
            "kind": tag, "text": text,
            "x0": x0, "y0": y0, "x1": x1, "y1": y1,
            "flipH": xf["flipH"], "flipV": xf["flipV"],
            "embed": blip.get(f"{RNS}embed") if blip is not None else "",
        })


# --- 슬라이드별 처리 ------------------------------------------------
slides = sorted(n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
for s in slides:
    idx = "".join(c for c in os.path.basename(s) if c.isdigit())
    print(f"\n[1] ===== {s} =====")

    rels = ET.fromstring(z.read(f"ppt/slides/_rels/{os.path.basename(s)}.rels"))
    rmap = {r.get("Id"): r.get("Target") for r in rels}

    root = ET.fromstring(z.read(s))
    spTree = root.find("p:cSld/p:spTree", NS)
    gx = read_xfrm(spTree.find("p:grpSpPr/a:xfrm", NS))
    tf = (0.0, 0.0, 1.0, 1.0, 0.0, 0.0)
    if gx and gx.get("chcx"):
        tf = (gx["x"], gx["y"], gx["cx"] / gx["chcx"], gx["cy"] / gx["chcy"], gx["chx"], gx["chy"])

    items = []
    walk(spTree, tf, items)

    pics = [it for it in items if it["kind"] == "pic"]
    if not pics:
        print("    배경 이미지 없음 -> 건너뜀")
        continue
    pic = max(pics, key=lambda d: (d["x1"] - d["x0"]) * (d["y1"] - d["y0"]))

    target = rmap.get(pic["embed"], "")
    media = "ppt/" + target.replace("../", "")
    bg_path = os.path.join(CACHE, f"slide{idx}_bg.png")
    with open(bg_path, "wb") as f:
        f.write(z.read(media))
    img = Image.open(bg_path)
    W, H = img.size
    print(f"[2] 배경: {media} -> {bg_path}  ({W}x{H}px)")
    print(f"[3] pic 슬라이드 좌표(in): x {pic['x0']/914400:.2f}~{pic['x1']/914400:.2f}, "
          f"y {pic['y0']/914400:.2f}~{pic['y1']/914400:.2f}  종횡비 "
          f"{(pic['x1']-pic['x0'])/(pic['y1']-pic['y0']):.2f} vs 이미지 {W/H:.2f}")

    # 슬라이드 EMU -> 배경 이미지 픽셀
    pw, ph = pic["x1"] - pic["x0"], pic["y1"] - pic["y0"]
    to_px = lambda x, y: ((x - pic["x0"]) / pw * W, (y - pic["y0"]) / ph * H)

    rows = []
    for it in items:
        if it["kind"] == "pic":
            continue
        px0, py0 = to_px(it["x0"], it["y0"])
        px1, py1 = to_px(it["x1"], it["y1"])
        # 지시선: flip 에 따라 화살표 끝점(=요소 위치)이 달라진다
        tipx = px0 if it["flipH"] else px1
        tipy = py0 if it["flipV"] else py1
        rows.append({
            "kind": it["kind"], "text": it["text"],
            "px0": round(px0, 1), "py0": round(py0, 1),
            "px1": round(px1, 1), "py1": round(py1, 1),
            "tip_x": round(tipx, 1), "tip_y": round(tipy, 1),
        })

    csv_path = os.path.join(CACHE, f"slide{idx}_labels.csv")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"[4] 라벨 {len(rows)}개 -> {csv_path}")
    for rw in rows:
        if rw["text"]:
            print(f"    {rw['text'][:34]:<36} box=({rw['px0']:.0f},{rw['py0']:.0f})-"
                  f"({rw['px1']:.0f},{rw['py1']:.0f})")

    # --- 검증용 오버레이 그림 ---
    fig, ax = plt.subplots(figsize=(W / 100, H / 100), dpi=100)
    ax.imshow(img)
    for rw in rows:
        if rw["kind"] == "cxnSp":
            ax.plot([rw["px0"], rw["px1"]], [rw["py0"], rw["py1"]], "-", lw=1.2, color="#0066ff")
            ax.plot(rw["tip_x"], rw["tip_y"], "o", ms=6, color="#0066ff")
        elif rw["text"]:
            ax.add_patch(plt.Rectangle((rw["px0"], rw["py0"]), rw["px1"] - rw["px0"],
                                       rw["py1"] - rw["py0"], fill=False, ec="#ff2d2d", lw=1.2))
            ax.text(rw["px0"], rw["py0"] - 3, rw["text"][:22], color="#ff2d2d", fontsize=7)
    ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    ov = os.path.join(OUTDIR, f"hotspot_overlay_slide{idx}.png")
    fig.savefig(ov, bbox_inches="tight", dpi=110)
    plt.close(fig)
    print(f"[5] 오버레이 -> {ov}")

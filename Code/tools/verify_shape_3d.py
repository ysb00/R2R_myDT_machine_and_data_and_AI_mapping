# ============================================================
# 역할 : shapes/r2r_print_3d.json 의 요소 배치가 맞는지 두 가지로 확인한다.
#        (1) 그림  - 측면도(X-Z) / 평면도(X-Y) 에 블록을 그려 눈으로 본다
#        (2) 자동  - 2D 도면의 요소 배치 순서와 3D 좌표 순서가 일치하는지 검사한다
#
#   (2)가 핵심이다. 2D 도면(shapes/r2r_print_2d.json)은 3D 와 완전히 독립적으로
#   pptx 지시선에서 뽑은 좌표다. 두 좌표계가 서로를 모르는 상태에서
#   요소의 좌우 순서(2D x ↔ 3D x)와 상하 순서(2D y ↔ 3D z, 부호 반대)가 일치한다면
#   매핑이 맞다고 볼 근거가 된다. 어긋나면 그 쌍을 찍어서 보여준다.
#
#   주의 : 2D 도면은 개략도라 '간격'은 축척이 맞지 않는다. 그래서 거리가 아니라
#          '순서'만 비교한다.
#
# 입력 : shapes/r2r_print_3d.json, shapes/r2r_print_2d.json, config/line.yaml
# 출력 : outputs/verify_shape_3d.png + 콘솔 검사 결과
# 실행 : python Code/tools/verify_shape_3d.py
# ============================================================
import os, json, sys, itertools
import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: os.path.join(ROOT, *[x.replace("/", os.sep) for x in a])

# 한글이 들어간 그림은 Malgun Gothic 을 지정해야 깨지지 않는다 (기본 DejaVu Sans 에 글리프 없음)
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

with open(P("shapes", "r2r_print_3d.json"), encoding="utf-8") as f:
    S3 = json.load(f)
with open(P("shapes", "r2r_print_2d.json"), encoding="utf-8") as f:
    S2 = json.load(f)
with open(P("config", "line.yaml"), encoding="utf-8") as f:
    LINE = yaml.safe_load(f)
NAME = {e["id"]: e["name"] for e in LINE["elements"]}

E3 = {e["element_id"]: e for e in S3["elements"]}
E2 = {h["element_id"]: h for h in S2["hotspots"]}
print(f"[1] 3D 요소 {len(E3)}개 / 2D 핫스팟 {len(E2)}개")

# ------------------------------------------------------------
# [2] 순서 일치 검사 — 2D 와 3D 가 독립 출처이므로 이것이 교차검증이 된다
# ------------------------------------------------------------
both = [eid for eid in E3 if eid in E2 and E3[eid]["enabled"]]
print(f"\n[2] 양쪽에 다 있는 v1 요소 {len(both)}개로 순서 검사")

print(f"    {'element_id':<16}{'2D x':>7}{'2D y':>7}   {'3D X':>9}{'3D Z':>9}   근거")
for eid in sorted(both, key=lambda e: E3[e]["center"][0]):
    c, h = E3[eid]["center"], E2[eid]
    print(f"    {eid:<16}{h['x']:>7}{h['y']:>7}   {c[0]:>9.0f}{c[2]:>9.0f}   "
          f"{E3[eid]['confidence']}")

# 두 좌표계 모두에서 '충분히 떨어진' 쌍만 따진다. 2D 는 개략도라 수십 mm 차이를
# 표현하지 못하므로, 그런 쌍까지 검사하면 의미 없는 불일치가 잡힌다.
TOL_2D_PX, TOL_3D_MM = 25, 60
x_fail, z_fail, skipped = [], [], 0
for a, b in itertools.combinations(both, 2):
    x2 = E2[a]["x"] - E2[b]["x"]
    x3 = E3[a]["center"][0] - E3[b]["center"][0]
    # 2D 는 화면좌표라 y 가 아래로 증가한다. 3D 의 z 는 위로 증가하므로 부호가 반대여야 한다.
    y2 = E2[a]["y"] - E2[b]["y"]
    z3 = E3[a]["center"][2] - E3[b]["center"][2]
    if abs(x2) >= TOL_2D_PX and abs(x3) >= TOL_3D_MM and (x2 > 0) != (x3 > 0):
        x_fail.append((a, b, x2, x3))
    if abs(y2) >= TOL_2D_PX and abs(z3) >= TOL_3D_MM and (y2 > 0) != (z3 < 0):
        z_fail.append((a, b, y2, z3))
    if abs(x3) < TOL_3D_MM or abs(z3) < TOL_3D_MM:
        skipped += 1

n_pair = len(both) * (len(both) - 1) // 2
print(f"\n    쌍 {n_pair}개 검사 (3D 차이가 {TOL_3D_MM}mm 미만이라 판정 보류한 축: {skipped}건)")

# 좌우(웹 진행방향) 순서 — 2D 도면이 가장 믿을 만한 축이다. 어긋나면 매핑 오류로 본다.
if x_fail:
    print(f"    [실패] 좌우 순서 불일치 {len(x_fail)}건")
    for a, b, d2, d3 in x_fail:
        print(f"        {a} vs {b} : 2D차 {d2:+.0f}px, 3D차 {d3:+.0f}mm")
else:
    print("    좌우(웹 진행방향) 순서 불일치 0건 - 매핑이 2D 배치와 일치")

# 상하 순서 — 2D pptx 는 개략도라 높이 표현이 부정확하다(아래 주석 참조).
# 따라서 불일치가 있어도 실패로 보지 않고 '확인 대상'으로만 보고한다.
if z_fail:
    print(f"    [경고] 상하 순서 불일치 {len(z_fail)}건 - 2D 개략도의 높이 표현 한계일 수 있음")
    for a, b, d2, d3 in z_fail:
        print(f"        {a} vs {b} : 2D차 {d2:+.0f}px, 3D차 {d3:+.0f}mm")
    inv = {e for f in z_fail for e in f[:2]}
    common = [e for e in inv if all(e in f[:2] for f in z_fail)]
    if common:
        print(f"        -> 불일치가 모두 {', '.join(common)} 에 몰려 있다. "
              f"해당 요소의 2D 높이 표기를 재확인할 것.")
else:
    print("    상하 순서 불일치 0건")

# ------------------------------------------------------------
# [3] 그림 — 입체도 + 측면도(X-Z) / 평면도(X-Y)
#     입체도는 대시보드 3D 탭에서 보이는 배치를 정적으로 확인하기 위한 것이다
#     (대시보드는 plotly, 여기는 matplotlib 이라 스타일은 다르고 배치만 같다).
# ------------------------------------------------------------
COL = {"confirmed": "#e8112d", "ambiguous": "#7b3fb8", "estimated": "#f08c00"}
ext = S3["extent"]

# 입체도는 별도 파일로 뺀다. matplotlib 3D 는 subplot 안에 넣으면 여백이 크게 남아
# 설비처럼 가늘고 긴 형상이 읽을 수 없을 만큼 작아진다.
fig_iso = plt.figure(figsize=(17, 7.5))
ax3 = fig_iso.add_subplot(111, projection="3d")


def cuboid(b):
    # 역할: bbox dict -> Poly3DCollection 용 면 6개
    x0, x1 = b["x_min"], b["x_max"]
    y0, y1 = b["y_min"], b["y_max"]
    z0, z1 = b["z_min"], b["z_max"]
    return [[(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
            [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
            [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
            [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)],
            [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]]


for c in S3["context"]:
    ax3.add_collection3d(Poly3DCollection(cuboid(c["bbox"]), facecolor="#c8ccd2",
                                          edgecolor="#b8bec6", lw=0.4, alpha=0.10))
live = [e for e in S3["elements"] if e["enabled"]]
# 권취부에 요소 5개가 x 4500~5300 안에 몰려 있어 라벨이 겹친다. 높이순으로 계단식 배치.
stagger = {e["element_id"]: i for i, e in
           enumerate(sorted(live, key=lambda e: -e["center"][2]))}
for e in live:
    col = COL[e["confidence"]]
    ax3.add_collection3d(Poly3DCollection(cuboid(e["bbox"]), facecolor=col,
                                          edgecolor=col, lw=0.6, alpha=0.8))
    cx, cy, _ = e["center"]
    k = stagger[e["element_id"]]
    ax3.text(cx, cy, e["bbox"]["z_max"] + 110 + 230 * (k % 3),
             NAME.get(e["element_id"], e["element_id"]),
             color=col, fontsize=9, fontweight="bold",
             ha=("right" if k % 2 else "left"))

ax3.set_xlim(ext["x_min"], ext["x_max"])
ax3.set_ylim(ext["y_min"], ext["y_max"])
ax3.set_zlim(ext["z_min"], ext["z_max"] + 400)
ax3.set_box_aspect((ext["x_max"] - ext["x_min"],
                    ext["y_max"] - ext["y_min"],
                    ext["z_max"] - ext["z_min"]), zoom=1.35)   # 실제 비율 유지
ax3.view_init(elev=20, azim=-66)
ax3.set_xlabel("웹 진행방향 X (mm)", fontsize=9)
ax3.set_ylabel("폭 Y (mm)", fontsize=9)
ax3.set_zlabel("높이 Z (mm)", fontsize=9)
ax3.tick_params(labelsize=7)
ax3.set_title("R2R 인쇄설비 3D 형상 — 대시보드 3D 탭에서 보이는 배치\n"
              "빨강=확정 · 보라=번호배정 미확정 (TS02/TS03)", fontsize=12)
fig_iso.tight_layout()
out_iso = P("outputs", "verify_shape_3d_iso.png")
os.makedirs(P("outputs"), exist_ok=True)
fig_iso.savefig(out_iso, dpi=115, bbox_inches="tight")
plt.close(fig_iso)

fig, axes = plt.subplots(2, 1, figsize=(16, 9))

for ax, (h_key, v_key, title, vlabel) in zip(axes, [
        ("x", "z", "측면도 (X-Z) — 웹 진행방향 x 높이", "높이 Z (mm)"),
        ("x", "y", "평면도 (X-Y) — 웹 진행방향 x 설비 폭", "폭 Y (mm)")]):
    for c in S3["context"]:
        b = c["bbox"]
        ax.add_patch(Rectangle((b[f"{h_key}_min"], b[f"{v_key}_min"]),
                               b[f"{h_key}_max"] - b[f"{h_key}_min"],
                               b[f"{v_key}_max"] - b[f"{v_key}_min"],
                               fc="#dfe3e8", ec="#b8bec6", lw=1.0, alpha=0.5, zorder=1))
        ax.text((b[f"{h_key}_min"] + b[f"{h_key}_max"]) / 2, b[f"{v_key}_max"],
                c["name"], ha="center", va="bottom", fontsize=8, color="#8a9099", zorder=2)

    for e in S3["elements"]:
        b, col = e["bbox"], COL[e["confidence"]]
        on = e["enabled"]
        ax.add_patch(Rectangle((b[f"{h_key}_min"], b[f"{v_key}_min"]),
                               b[f"{h_key}_max"] - b[f"{h_key}_min"],
                               b[f"{v_key}_max"] - b[f"{v_key}_min"],
                               fc=col, ec=col, lw=1.6, alpha=0.55 if on else 0.18,
                               ls="-" if on else "--", zorder=3))
        if on:
            hc = (b[f"{h_key}_min"] + b[f"{h_key}_max"]) / 2
            vc = (b[f"{v_key}_min"] + b[f"{v_key}_max"]) / 2
            ax.annotate(NAME.get(e["element_id"], e["element_id"]),
                        (hc, vc), textcoords="offset points", xytext=(0, 16),
                        ha="center", fontsize=9, fontweight="bold", color=col,
                        arrowprops=dict(arrowstyle="-", color=col, lw=0.8), zorder=4)

    ax.set_xlim(ext["x_min"] - 150, ext["x_max"] + 150)
    ax.set_ylim(ext[f"{v_key}_min"] - 150, ext[f"{v_key}_max"] + 350)
    ax.set_title(title, fontsize=11)
    ax.set_xlabel("웹 진행방향 X (mm)", fontsize=9)
    ax.set_ylabel(vlabel, fontsize=9)
    ax.set_aspect("equal")
    ax.grid(alpha=0.25, lw=0.5)

fig.suptitle("R2R 인쇄설비 3D 형상 (A안 - STEP 바운딩박스 블록)   "
             "빨강=확정 · 보라=번호배정 미확정 · 주황=추정 · 점선=보류", fontsize=12)
fig.tight_layout()
os.makedirs(P("outputs"), exist_ok=True)
out = P("outputs", "verify_shape_3d.png")
fig.savefig(out, dpi=110, bbox_inches="tight")
plt.close(fig)
print(f"\n[3] 확인 그림 -> {out_iso}   (입체도)")
print(f"              -> {out}   (측면도 · 평면도)")

# ------------------------------------------------------------
# [4] 메시 캐시가 있으면 실루엣도 확인한다
#     삼각형 수십만 개를 matplotlib 으로 면까지 그리면 너무 느리므로,
#     정점을 투영해 점으로 찍는다. '장비 형태로 보이는가'를 보는 데는 이것으로 충분하다.
# ------------------------------------------------------------
import numpy as np

mp = P("cache", "shapes", "mesh_3d.npz")
if not os.path.exists(mp):
    print(f"[4] 메시 캐시 없음 ({mp}) - 실루엣 확인 생략")
else:
    z = np.load(mp, allow_pickle=False)
    meta = json.loads(str(z["_meta"][0])) if "_meta" in z.files else {}
    groups = {k[:-2]: z[k] for k in z.files if k.endswith(":v")}
    ntri = sum(len(z[k]) for k in z.files if k.endswith(":f"))
    print(f"[4] 메시 {len(groups)}그룹 / 삼각형 {ntri:,} / "
          f"본체 deflection {meta.get('body_deflection')}mm, "
          f"요소 deflection {meta.get('elem_deflection')}mm")

    fig2, ax2 = plt.subplots(2, 1, figsize=(17, 9))
    for ax, (ai, bi, ttl, ylab) in zip(ax2, [
            (0, 2, "메시 측면도 (X-Z)", "높이 Z (mm)"),
            (0, 1, "메시 평면도 (X-Y)", "폭 Y (mm)")]):
        for g, v in groups.items():
            kind, name = g.split(":", 1)
            if kind == "U":
                ax.scatter(v[:, ai], v[:, bi], s=0.12, c="#9aa5ad", lw=0, alpha=0.35)
        for g, v in groups.items():
            kind, name = g.split(":", 1)
            if kind != "E":
                continue
            e = E3.get(name)
            col = COL[e["confidence"]] if e else "#888"
            on = bool(e and e["enabled"])
            ax.scatter(v[:, ai], v[:, bi], s=0.3 if on else 0.12,
                       c=col if on else "#9aa5ad", lw=0, alpha=0.85 if on else 0.35)
            if on:
                ax.annotate(NAME.get(name, name),
                            (e["center"][ai], e["bbox"][("x", "y", "z")[bi] + "_max"]),
                            textcoords="offset points", xytext=(0, 14), ha="center",
                            fontsize=9, fontweight="bold", color=col,
                            arrowprops=dict(arrowstyle="-", color=col, lw=0.8))
        ax.set_aspect("equal")
        ax.set_title(ttl, fontsize=11)
        ax.set_xlabel("웹 진행방향 X (mm)", fontsize=9)
        ax.set_ylabel(ylab, fontsize=9)
        ax.grid(alpha=0.2, lw=0.4)
    fig2.suptitle(f"STEP 실제 형상 메시 (삼각형 {ntri:,}) — "
                  f"회색=설비 본체 · 빨강=확정 요소 · 보라=번호배정 미확정", fontsize=12)
    fig2.tight_layout()
    out_mesh = P("outputs", "verify_mesh_3d.png")
    fig2.savefig(out_mesh, dpi=115, bbox_inches="tight")
    plt.close(fig2)
    print(f"              -> {out_mesh}   (메시 실루엣)")

if x_fail:
    sys.exit(1)

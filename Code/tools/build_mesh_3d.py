# ============================================================
# 역할 : STEP 어셈블리를 테셀레이션해 '실제 형상' 메시 캐시를 만든다 (B안).
#
# 왜 필요한가 — A안(바운딩박스 블록)은 요소 배치·클릭·태그 연결을 증명했지만
#   화면이 장비로 보이지 않는다. 참조 렌더(digital twin machine 예시)처럼
#   본체는 옅게 깔고 매핑된 요소만 강조하려면 실제 메시가 있어야 한다.
#
# 가장 큰 제약은 삼각형 수다. 정밀 메시(deflection 5mm)는 600~800만개로 추정되며
#   plotly Mesh3d 로는 불가능하다. 따라서 두 가지로 줄인다.
#     (1) deflection 을 키운다       - 곡면을 거칠게 근사
#     (2) 작은 부품을 버린다          - 볼트·베어링·와셔가 부품 수의 대부분이다
#   둘 다 '형상 인지'에는 거의 영향이 없고 삼각형 수에는 결정적이다.
#
# 입력 : Machine_information_R2R_printing/3D design diagram/*.stp  (비공개)
#        shapes/r2r_print_3d.json  (요소 매핑 - 어느 서브어셈블리가 어느 element 인지)
# 출력 : cache/shapes/mesh_3d.npz  (그룹별 정점/삼각형. git 추적 안 함)
#
# 실행 : python Code/tools/build_mesh_3d.py            측정만 (기본)
#        python Code/tools/build_mesh_3d.py --write    측정 후 캐시 저장
#        옵션: --deflection 25 --min-size 90
#
# 주의 : 1회성이다. 대시보드는 npz 만 읽으며 OCP 를 import 하지 않는다.
# ============================================================
import os, sys, time, json, argparse
import numpy as np

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: os.path.join(ROOT, *[x.replace("/", os.sep) for x in a])

STP = P("Machine_information_R2R_printing", "3D design diagram",
        "R2R SCREEN PRINTER TOTAL ASSY_2026.02.26.stp")
OUT = P("cache", "shapes", "mesh_3d.npz")

# 본체와 요소를 '다른 정밀도'로 뽑는다.
#   본체(U:*)  - 장비처럼 보이기만 하면 되므로 거칠게. 삼각형의 대부분이 여기서 나온다.
#   요소(E:*)  - 클릭 대상이고 가까이 들여다보므로 곱게. 부품 수가 적어 거의 공짜다.
ap = argparse.ArgumentParser()
ap.add_argument("--body-deflection", type=float, default=60.0)
ap.add_argument("--body-min-size", type=float, default=180.0)
ap.add_argument("--elem-deflection", type=float, default=8.0)
ap.add_argument("--elem-min-size", type=float, default=20.0)
# 정밀도는 '역할'이 아니라 '물리적 크기'로 정한다. PRINT_UNIT·DRY_UNIT 처럼 1 m 넘는
# 구조물까지 요소라는 이유로 곱게 깎으면 삼각형이 폭발하고, 화면상 이득은 없다.
ap.add_argument("--elem-max-extent", type=float, default=700.0,
                help="요소 bbox 최대변이 이보다 크면 본체와 같은 거친 정밀도를 쓴다(mm)")
ap.add_argument("--angular", type=float, default=0.8, help="각 편차(rad)")
ap.add_argument("--write", action="store_true", help="캐시 파일로 저장")
args = ap.parse_args()

t_all = time.time()


def mem():
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        return 0.0


def mark(msg, t0):
    print(f"    [{time.time()-t0:7.1f}s | {mem():7.0f} MB] {msg}", flush=True)


# ------------------------------------------------------------
# [1] 요소 매핑 읽기 — A안에서 쓴 것과 같은 정의를 재사용한다
# ------------------------------------------------------------
with open(P("shapes", "r2r_print_3d.json"), encoding="utf-8") as f:
    S3 = json.load(f)

# element 판별용: (이름 접두사, 중심 허용범위). r2r_print_3d.json 의 bbox 를 그대로 쓴다.
ELEM_MATCH = []
ELEM_FINE = set()            # 곱게 깎을 '작은' 요소들
for e in S3["elements"]:
    if max(e["size"]) <= args.elem_max_extent:
        ELEM_FINE.add(e["element_id"])
    for nm in e["step_names"]:
        ELEM_MATCH.append((nm, e["bbox"], e["element_id"]))
UNIT_OF = {c["unit"]: c["bbox"] for c in S3["context"]}
print(f"[1] 요소 {len(S3['elements'])}개 / 배경 유닛 {len(S3['context'])}개 매핑 로드")
print(f"    본체 deflection={args.body_deflection}mm min_size={args.body_min_size}mm / "
      f"요소 deflection={args.elem_deflection}mm min_size={args.elem_min_size}mm")

from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
from OCP.TDF import TDF_Label
from OCP.collections import Sequence_TDF_Label
from OCP.TDataStd import TDataStd_Name
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
mark("OCP import", t_all)

# ------------------------------------------------------------
# [2] 읽기
# ------------------------------------------------------------
t0 = time.time()
doc = TDocStd_Document(TCollection_ExtendedString("doc"))
rd = STEPCAFControl_Reader()
rd.SetNameMode(True); rd.SetColorMode(False); rd.SetLayerMode(False)
rd.ReadFile(STP)
mark("ReadFile", t0)
t0 = time.time()
rd.Transfer(doc)
mark("Transfer", t0)

st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
free = Sequence_TDF_Label()
st.GetFreeShapes(free)


def label_name(lab):
    nm = TDataStd_Name()
    if lab.FindAttribute(TDataStd_Name.GetID_s(), nm):
        return nm.Get().ToExtString()
    return "<noname>"


def comps_of(lab):
    s = Sequence_TDF_Label()
    XCAFDoc_ShapeTool.GetComponents_s(lab, s)
    return [s.Value(k) for k in range(1, s.Length() + 1)]


def ref_label(c):
    ref = TDF_Label()
    if XCAFDoc_ShapeTool.GetReferredShape_s(c, ref):
        return ref
    return c


def ref_name(c):
    n = label_name(ref_label(c))
    return n if n and n != "<noname>" else label_name(c)


# ------------------------------------------------------------
# [3] 테셀레이션은 [5] 에서 본체/요소 각각 한 번씩, 총 두 번 돌린다.
#     삼각형은 TFace 에 저장되어 모든 인스턴스가 공유하므로 루트 한 번이면 전체가 덮인다.
#     (두 번째 호출이 첫 번째 결과를 덮어쓰므로 '거친 패스 -> 수집 -> 고운 패스 -> 수집' 순서)
# ------------------------------------------------------------
roots = [st.GetShape_s(free.Value(i)) for i in range(1, free.Length() + 1)]


# ------------------------------------------------------------
# [4] 그룹 판정 — 이 부품이 어느 요소/유닛에 속하는가
# ------------------------------------------------------------
def inside(b, cx, cy, cz, pad=1.0):
    return (b["x_min"] - pad <= cx <= b["x_max"] + pad
            and b["y_min"] - pad <= cy <= b["y_max"] + pad
            and b["z_min"] - pad <= cz <= b["z_max"] + pad)


def unit_of(cx, cy, cz):
    for u, b in UNIT_OF.items():
        if inside(b, cx, cy, cz, pad=50.0):
            return u
    return "OTHER"


# ------------------------------------------------------------
# [5] 순회 + 삼각형 수집
# ------------------------------------------------------------
groups = {}          # group_key -> [verts list, tris list, n_vert_offset]
stat = {"part_total": 0, "part_kept": 0, "part_small": 0, "tri": 0}


def add_faces(shape, key):
    # 역할: 전역 위치가 반영된 shape 의 면들에서 삼각형을 읽어 그룹에 쌓는다.
    g = groups.setdefault(key, {"v": [], "f": [], "n": 0})
    ex = TopExp_Explorer(shape, TopAbs_FACE)
    while ex.More():
        face = TopoDS.Face(ex.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        ex.Next()
        if tri is None:
            continue
        nb_n, nb_t = tri.NbNodes(), tri.NbTriangles()
        if nb_n == 0 or nb_t == 0:
            continue
        trsf = loc.Transformation()
        pts = np.empty((nb_n, 3), dtype=np.float32)
        for a in range(1, nb_n + 1):
            p = tri.Node(a).Transformed(trsf)       # 면의 위치변환을 적용 -> 전역좌표
            pts[a - 1] = (p.X(), p.Y(), p.Z())
        idx = np.empty((nb_t, 3), dtype=np.int32)
        for a in range(1, nb_t + 1):
            n1, n2, n3 = tri.Triangle(a).Get()
            idx[a - 1] = (n1 - 1, n2 - 1, n3 - 1)
        g["v"].append(pts)
        g["f"].append(idx + g["n"])
        g["n"] += nb_n
        stat["tri"] += nb_t


def walk(lab, loc, depth, group, want, min_size):
    # group : 조상에서 이미 확정된 요소 그룹 ("E", eid) 또는 None.
    #         None 이면 그 부품은 본체이고, 소속 유닛은 '부품 자신의 위치'로 정한다.
    #         (최상위에서 유닛을 한 번 정해 상속시키면 전체가 한 유닛으로 뭉쳐버린다)
    # want  : "body" 면 본체 부품만, "elem" 이면 요소 부품만 수집한다.
    for c in comps_of(lab):
        shp = st.GetShape_s(c)
        if shp.IsNull():
            continue
        gshp = shp.Moved(loc)
        rl = ref_label(c)
        nch = len(comps_of(rl))

        box = Bnd_Box()
        BRepBndLib.Add_s(gshp, box, True)        # 테셀레이션 결과를 써서 빠르게
        if box.IsVoid():
            continue
        lo, hi = box.CornerMin(), box.CornerMax()
        sx, sy, sz = hi.X() - lo.X(), hi.Y() - lo.Y(), hi.Z() - lo.Z()
        cx, cy, cz = (lo.X() + hi.X()) / 2, (lo.Y() + hi.Y()) / 2, (lo.Z() + hi.Z()) / 2

        # 이 노드가 매핑된 요소인가 — 이름과 위치가 둘 다 맞아야 한다
        grp = group
        if grp is None:
            name = ref_name(c)
            for nm, b, eid in ELEM_MATCH:
                if name.startswith(nm.split(":")[0]) and inside(b, cx, cy, cz, pad=5.0):
                    grp = ("E", eid)
                    break

        if nch:
            walk(rl, gshp.Location(), depth + 1, grp, want, min_size)
            continue

        # 리프 부품. 정밀도 등급은 '작은 요소인가'로만 정한다.
        is_fine = grp is not None and grp[1] in ELEM_FINE
        if (want == "elem") != is_fine:
            continue
        stat["part_total"] += 1
        if max(sx, sy, sz) < min_size:
            stat["part_small"] += 1
            continue
        stat["part_kept"] += 1
        add_faces(gshp, grp if grp is not None else ("U", unit_of(cx, cy, cz)))


# 거친 패스(본체) -> 고운 패스(요소). 순서를 바꾸면 고운 삼각형이 덮어써진다.
for want, defl, msz in (("body", args.body_deflection, args.body_min_size),
                        ("elem", args.elem_deflection, args.elem_min_size)):
    t0 = time.time()
    for r in roots:
        BRepMesh_IncrementalMesh(r, defl, False, args.angular, True)
    mark(f"[{want}] 테셀레이션 deflection={defl}", t0)
    t0 = time.time()
    before = stat["tri"]
    for i in range(1, free.Length() + 1):
        walk(free.Value(i), TopLoc_Location(), 0, None, want, msz)
    mark(f"[{want}] 수집 - 삼각형 +{stat['tri']-before:,}", t0)

print(f"    부품 {stat['part_kept']}/{stat['part_total']} 채택 "
      f"(작아서 제외 {stat['part_small']})")

# ------------------------------------------------------------
# [6] 결과 요약
# ------------------------------------------------------------
print(f"\n[6] 그룹별 삼각형")
packed, total_tri, total_vert = {}, 0, 0
for key, g in sorted(groups.items(), key=lambda kv: -sum(len(f) for f in kv[1]["f"])):
    if not g["v"]:
        continue
    V = np.concatenate(g["v"]).astype(np.float32)
    F = np.concatenate(g["f"]).astype(np.int32)
    kind, name = key
    gk = f"{kind}:{name}"
    packed[gk + ":v"] = V
    packed[gk + ":f"] = F
    total_tri += len(F); total_vert += len(V)
    print(f"    {gk:<24} 정점 {len(V):>9,}  삼각형 {len(F):>9,}")

mb = (total_vert * 3 * 4 + total_tri * 3 * 4) / 1e6
print(f"\n[7] 합계 - 정점 {total_vert:,} / 삼각형 {total_tri:,} / 바이너리 약 {mb:.1f} MB")
if total_tri > 600_000:
    print("    [!] plotly Mesh3d 로는 과도하다. deflection 을 키우거나 min-size 를 올릴 것.")
elif total_tri > 300_000:
    print("    [~] 무거운 편이다. 브라우저에서 회전이 버벅이면 설정을 더 거칠게.")
else:
    print("    [v] plotly Mesh3d 로 렌더 가능한 수준.")

if args.write:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    packed["_meta"] = np.array([json.dumps({
        "body_deflection": args.body_deflection, "body_min_size": args.body_min_size,
        "elem_deflection": args.elem_deflection, "elem_min_size": args.elem_min_size,
        "angular": args.angular, "tri": int(total_tri), "vert": int(total_vert),
        "part_kept": stat["part_kept"], "part_total": stat["part_total"],
    }, ensure_ascii=False)])
    np.savez_compressed(OUT, **packed)
    print(f"[8] -> {OUT}  ({os.path.getsize(OUT)/1e6:.1f} MB)")
else:
    print("[8] 측정만 수행했다. 저장하려면 --write 를 붙일 것.")

print(f"\n전체 {time.time()-t_all:.0f}s / 메모리 {mem():.0f} MB")

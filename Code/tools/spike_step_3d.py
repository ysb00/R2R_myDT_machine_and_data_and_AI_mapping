# ============================================================
# 역할 : 3D STEP 활용 가능성 스파이크. 본작업 전에 아래 3가지만 실측한다.
#        (1) 457MB STEP 이 열리는가, 시간·메모리는 얼마인가
#        (2) 서브어셈블리 이름과 바운딩박스를 얻을 수 있는가
#        (3) 테셀레이션 삼각형 수가 웹 렌더링 가능한 수준인가
# 입력 : Machine_information_R2R_printing/3D design diagram/*.stp  (비공개, 읽기 전용)
# 출력 : outputs/spike_step_subassemblies.csv   서브어셈블리별 bbox / 부피 / 삼각형 수
#        콘솔 단계별 소요시간
# 주의 : 실패해도 2D 경로에는 영향이 없다. 실패 시 어디서 막혔는지만 남긴다.
# ============================================================
import os, time, csv

t_all = time.time()
STP = (r"c:\Users\KIMM\research\myDT\Machine_information_R2R_printing"
       r"\3D design diagram\R2R SCREEN PRINTER TOTAL ASSY_2026.02.26.stp")
OUT = r"c:\Users\KIMM\research\myDT\outputs"
os.makedirs(OUT, exist_ok=True)


def mem():
    # 역할: 현재 프로세스 메모리(MB). psutil 없으면 0 반환.
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        return 0.0


def mark(msg, t0):
    print(f"    [{time.time()-t0:7.1f}s | {mem():7.0f} MB] {msg}", flush=True)


print(f"[1] 파일 {os.path.getsize(STP)/1e6:.0f} MB")

from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
from OCP.TDF import TDF_Label
from OCP.collections import Sequence_TDF_Label   # OCP 8.x 는 여기에 시퀀스가 있다
from OCP.TDataStd import TDataStd_Name
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
mark("OCP import 완료", t_all)

# --- [2] 파일 읽기 ---------------------------------------------------
t0 = time.time()
doc = TDocStd_Document(TCollection_ExtendedString("doc"))
rd = STEPCAFControl_Reader()
rd.SetNameMode(True)
rd.SetColorMode(False)
rd.SetLayerMode(False)
status = rd.ReadFile(STP)
mark(f"ReadFile 완료 (status={status})", t0)

t0 = time.time()
rd.Transfer(doc)
mark("Transfer 완료", t0)

# --- [3] 어셈블리 트리에서 최상위 형상 추출 ---------------------------
st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
free = Sequence_TDF_Label()
st.GetFreeShapes(free)
print(f"[3] 최상위(free) 형상 {free.Length()}개")


def label_name(lab):
    # 역할: XCAF 라벨에서 사람이 읽을 이름을 꺼낸다 (반복 호출되어 함수로 둠)
    from OCP.TDataStd import TDataStd_Name
    nm = TDataStd_Name()
    if lab.FindAttribute(TDataStd_Name.GetID_s(), nm):
        return nm.Get().ToExtString()
    return "<noname>"


def comps_of(lab):
    # 역할: 라벨의 직속 컴포넌트 목록 (반복 호출되어 함수로 둠)
    s = Sequence_TDF_Label()
    XCAFDoc_ShapeTool.GetComponents_s(lab, s)
    return [s.Value(k) for k in range(1, s.Length() + 1)]


def ref_label(c):
    # 역할: 컴포넌트 라벨이 가리키는 '원본 형상 라벨'을 돌려준다.
    #       XCAF 에서 자식 컴포넌트는 참조 라벨 아래에 달려 있으므로,
    #       트리를 내려가려면 반드시 이쪽을 써야 한다.
    ref = TDF_Label()
    if XCAFDoc_ShapeTool.GetReferredShape_s(c, ref):
        return ref
    return c


def ref_name(c):
    # 역할: 컴포넌트가 참조하는 원본 라벨의 이름을 우선 사용
    n = label_name(ref_label(c))
    if n and n != "<noname>":
        return n
    return label_name(c)


MAX_DEPTH = 2           # 루트의 손자까지 (= 의미 있는 서브어셈블리 레벨)
rows, shape_by_name = [], {}


def walk(lab, path, depth):
    for c in comps_of(lab):
        name = ref_name(c)
        shp = st.GetShape_s(c)
        if shp.IsNull():
            continue
        t0 = time.time()
        box = Bnd_Box()
        BRepBndLib.Add_s(shp, box, False)
        if box.IsVoid():
            continue
        lo, hi = box.CornerMin(), box.CornerMax()      # OCP 8.x 는 Get() 대신 코너 사용
        xm, ym, zm = lo.X(), lo.Y(), lo.Z()
        xM, yM, zM = hi.X(), hi.Y(), hi.Z()
        rl = ref_label(c)
        n_child = len(comps_of(rl))
        rows.append({
            "depth": depth, "path": path, "name": name, "n_child": n_child,
            "x_min": round(xm, 1), "x_max": round(xM, 1), "x_center": round((xm + xM) / 2, 1),
            "y_center": round((ym + yM) / 2, 1), "z_center": round((zm + zM) / 2, 1),
            "size_x": round(xM - xm, 1), "size_y": round(yM - ym, 1), "size_z": round(zM - zm, 1),
            "bbox_s": round(time.time() - t0, 2),
        })
        shape_by_name.setdefault(name, shp)
        print(f"   {'  '*depth}{name[:44]:<46} 자식{n_child:>5}  "
              f"X {xm:8.0f}~{xM:8.0f}  크기 {xM-xm:7.0f}x{yM-ym:6.0f}x{zM-zm:6.0f}  "
              f"({time.time()-t0:.1f}s)", flush=True)
        if depth < MAX_DEPTH and n_child:
            walk(rl, path + " / " + name, depth + 1)   # 컴포넌트가 아니라 참조 라벨로 내려간다


for i in range(1, free.Length() + 1):
    top = free.Value(i)
    print(f"\n[4] ROOT {i}: {label_name(top)}")
    walk(top, label_name(top), 0)

csvp = os.path.join(OUT, "spike_step_subassemblies.csv")
if rows:
    with open(csvp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print(f"\n[5] 서브어셈블리 {len(rows)}개 -> {csvp}")

    # --- [6] 부품이 많은 서브어셈블리 3개를 거칠게 테셀레이션해 삼각형 수를 잰다 ----
    cand = sorted([r for r in rows if r["depth"] == 1], key=lambda r: -r["n_child"])[:3]
    print(f"\n[6] 테셀레이션 시험 (거친 설정: linear deflection 5.0 mm)")
    for r in cand:
        shp = shape_by_name.get(r["name"])
        if shp is None:
            continue
        t0 = time.time()
        BRepMesh_IncrementalMesh(shp, 5.0, False, 0.5, True)
        ntri = nface = 0
        ex = TopExp_Explorer(shp, TopAbs_FACE)
        while ex.More():
            tri = BRep_Tool.Triangulation_s(TopoDS.Face(ex.Current()), TopLoc_Location())
            if tri is not None:
                ntri += tri.NbTriangles()
            nface += 1
            ex.Next()
        print(f"    {r['name'][:40]:<42} 자식 {r['n_child']:>5}  면 {nface:>7,}  "
              f"삼각형 {ntri:>9,}  ({time.time()-t0:.0f}s)", flush=True)

print(f"\n[7] 전체 소요 {time.time()-t_all:.0f}s / 메모리 {mem():.0f} MB")

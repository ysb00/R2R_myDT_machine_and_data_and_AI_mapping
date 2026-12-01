# ============================================================
# 역할 : STEP 어셈블리 트리를 내려가며 서브어셈블리별 **전역좌표** 바운딩박스를 추출한다.
#
# 왜 필요한가 — spike_step_3d.py 의 한계
#   스파이크는 depth 1(루트 직속 자식)까지만 좌표가 전역이었다. depth 2 이하는
#   부모 어셈블리 기준 로컬 좌표라서 `1202-1100-000(REW FRAME ASSY)` 가 X≈0 으로 나왔다.
#   요소(element)를 개별로 3D 배치하려면 그 아래 레벨 좌표가 필요하므로,
#   여기서는 컴포넌트 변환(TopLoc_Location)을 루트부터 누적해 전역좌표로 복원한다.
#
#   누적 원리 : TopoDS_Shape.Moved(loc) 는 location 을 loc * 기존location 으로 '앞에서' 곱한다.
#               따라서 부모의 누적 location 으로 Moved 하면 그 자식은 전역 좌표가 되고,
#               그 결과 shape 의 Location() 이 다음 레벨의 누적 location 이 된다.
#
# 입력 : Machine_information_R2R_printing/3D design diagram/*.stp  (비공개, 읽기 전용)
# 출력 : cache/shapes/step_bbox_global.csv   서브어셈블리별 전역 bbox
#        (원본이 비공개 도면이므로 캐시에 두고 git 추적하지 않는다)
#
# 실행 : python Code/tools/extract_3d_bbox.py
#        약 2분 / 최대 3.5 GB 메모리. 데이터가 바뀌지 않으면 다시 돌릴 필요 없다.
#
# 주의 : OCP 8.x 는 버전마다 심볼이 다르다. 실측으로 확인한 것만 쓴다.
#        TDF_LabelSequence -> OCP.collections.Sequence_TDF_Label
#        Bnd_Box.Get()     -> CornerMin() / CornerMax()
#        자식 탐색은 컴포넌트 라벨이 아니라 GetReferredShape_s 로 얻은 '참조 라벨'로 내려간다.
# ============================================================
import os, sys, time, csv

# Windows 콘솔은 cp949 라서 '—' 같은 문자에서 UnicodeEncodeError 로 죽는다.
# 파일 출력(CSV)은 utf-8-sig 로 따로 쓰므로, 콘솔만 깨지게 두고 진행한다.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: os.path.join(ROOT, *[x.replace("/", os.sep) for x in a])

STP = P("Machine_information_R2R_printing", "3D design diagram",
        "R2R SCREEN PRINTER TOTAL ASSY_2026.02.26.stp")
OUT_CSV = P("cache", "shapes", "step_bbox_global.csv")

MAX_DEPTH = 3          # 루트 기준. depth 2~3 에 요소 단위 서브어셈블리가 있다.
MIN_SIZE_MM = 120.0    # 이보다 작은 서브어셈블리는 더 내려가지 않는다 (볼트·베어링류)

t_all = time.time()


def mem():
    # 역할: 현재 프로세스 메모리(MB). psutil 없으면 0.
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1e6
    except Exception:
        return 0.0


def mark(msg, t0):
    print(f"    [{time.time()-t0:7.1f}s | {mem():7.0f} MB] {msg}", flush=True)


if not os.path.exists(STP):
    sys.exit(f"STEP 파일 없음: {STP}")
print(f"[1] 파일 {os.path.getsize(STP)/1e6:.0f} MB")

from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
from OCP.TDF import TDF_Label
from OCP.collections import Sequence_TDF_Label
from OCP.TDataStd import TDataStd_Name
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.TopLoc import TopLoc_Location
mark("OCP import 완료", t_all)

# --- [2] 읽기 ---------------------------------------------------------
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

st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
free = Sequence_TDF_Label()
st.GetFreeShapes(free)
print(f"[3] 최상위(free) 형상 {free.Length()}개")


def label_name(lab):
    # 역할: XCAF 라벨에서 사람이 읽을 이름을 꺼낸다.
    nm = TDataStd_Name()
    if lab.FindAttribute(TDataStd_Name.GetID_s(), nm):
        return nm.Get().ToExtString()
    return "<noname>"


def comps_of(lab):
    # 역할: 라벨의 직속 컴포넌트 목록.
    s = Sequence_TDF_Label()
    XCAFDoc_ShapeTool.GetComponents_s(lab, s)
    return [s.Value(k) for k in range(1, s.Length() + 1)]


def ref_label(c):
    # 역할: 컴포넌트가 가리키는 '원본 형상 라벨'. 트리를 내려갈 때 반드시 이쪽을 쓴다.
    ref = TDF_Label()
    if XCAFDoc_ShapeTool.GetReferredShape_s(c, ref):
        return ref
    return c


def ref_name(c):
    # 역할: 컴포넌트가 참조하는 원본 라벨의 이름을 우선 사용.
    n = label_name(ref_label(c))
    return n if n and n != "<noname>" else label_name(c)


# --- [4] 전역좌표 누적 순회 -------------------------------------------
#   같은 이름의 서브어셈블리가 한 부모 아래 여러 번(다른 위치에) 들어가는 일이 흔하다
#   (예: 1202-1200-000 롤러가 리와인딩 유닛에 5개). 따라서 경로 문자열로는 인스턴스를
#   구분할 수 없어 uid / parent_uid 로 트리 구조를 명시적으로 기록한다.
rows = []
seen_pairs = set()      # (부모uid, 이름, 전역중심) 중복 억제용
next_uid = [0]


def walk(lab, parent_loc, depth, path, parent_uid):
    # 역할: 한 어셈블리 라벨의 자식들을 돌며 전역 bbox 를 기록하고, 조건을 만족하면 더 내려간다.
    #       parent_loc = 루트부터 이 어셈블리까지 누적된 변환.
    for c in comps_of(lab):
        shp = st.GetShape_s(c)          # 컴포넌트 자신의 로컬 변환이 이미 반영된 형상
        if shp.IsNull():
            continue
        g = shp.Moved(parent_loc)       # location = parent_loc * 로컬 -> 전역 좌표
        box = Bnd_Box()
        BRepBndLib.Add_s(g, box, False)
        if box.IsVoid():
            continue
        lo, hi = box.CornerMin(), box.CornerMax()
        xm, ym, zm = lo.X(), lo.Y(), lo.Z()
        xM, yM, zM = hi.X(), hi.Y(), hi.Z()
        sx, sy, sz = xM - xm, yM - ym, zM - zm

        name = ref_name(c)
        rl = ref_label(c)
        n_child = len(comps_of(rl))

        key = (parent_uid, name, round((xm + xM) / 2, 0), round((ym + yM) / 2, 0),
               round((zm + zM) / 2, 0))
        if key in seen_pairs:
            continue
        seen_pairs.add(key)

        next_uid[0] += 1
        uid = next_uid[0]
        rows.append({
            "uid": uid, "parent_uid": parent_uid,
            "depth": depth, "name": name, "parent": path.split(" / ")[-1], "path": path,
            "n_child": n_child,
            "x_min": round(xm, 1), "x_max": round(xM, 1), "x_center": round((xm + xM) / 2, 1),
            "y_min": round(ym, 1), "y_max": round(yM, 1), "y_center": round((ym + yM) / 2, 1),
            "z_min": round(zm, 1), "z_max": round(zM, 1), "z_center": round((zm + zM) / 2, 1),
            "size_x": round(sx, 1), "size_y": round(sy, 1), "size_z": round(sz, 1),
        })
        if depth <= 1:
            print(f"   {'  '*depth}{name[:42]:<44} 자식{n_child:>5}  "
                  f"X {xm:8.0f}~{xM:8.0f}  크기 {sx:7.0f}x{sy:6.0f}x{sz:6.0f}", flush=True)

        # 더 내려갈지 — 깊이 제한 + 너무 작은 부품은 요소 매핑에 쓸모가 없으므로 중단
        if depth < MAX_DEPTH and n_child and max(sx, sy, sz) >= MIN_SIZE_MM:
            walk(rl, g.Location(), depth + 1, path + " / " + name, uid)


t0 = time.time()
for i in range(1, free.Length() + 1):
    top = free.Value(i)
    print(f"\n[4] ROOT {i}: {label_name(top)}")
    walk(top, TopLoc_Location(), 0, label_name(top), 0)
mark(f"순회 완료 - 서브어셈블리 {len(rows)}개", t0)

# --- [5] 저장 ---------------------------------------------------------
os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(f"\n[5] -> {OUT_CSV}  ({len(rows)}행)")

# --- [6] 전역좌표가 제대로 복원됐는지 자기검증 -------------------------
#   검증 기준: 자식의 bbox 는 부모 bbox 안에 (수치오차 범위) 들어가야 한다.
#   로컬좌표가 섞여 있으면 이 조건이 깨진다. 스파이크의 실패 모드를 그대로 감지한다.
#   uid/parent_uid 로 보므로 같은 이름이 여러 인스턴스로 있어도 혼동되지 않는다.
TOL = 1.0
by_uid = {r["uid"]: r for r in rows}
bad, checked = 0, 0
for k in rows:
    p = by_uid.get(k["parent_uid"])
    if p is None:
        continue
    checked += 1
    over = max(p["x_min"] - k["x_min"], k["x_max"] - p["x_max"],
               p["y_min"] - k["y_min"], k["y_max"] - p["y_max"],
               p["z_min"] - k["z_min"], k["z_max"] - p["z_max"])
    if over > TOL:
        bad += 1
        if bad <= 8:
            print(f"    [!] {k['name'][:28]:<30} 가 부모 {p['name'][:24]:<26} 밖으로 "
                  f"{over:.1f} mm")
print(f"[6] 포함관계 검증 - {checked}건 중 위반 {bad}건"
      + ("  (전역좌표 복원 성공)" if bad == 0 else "  <- 확인 필요"))

print(f"\n[7] 전체 {time.time()-t_all:.0f}s / 메모리 {mem():.0f} MB")

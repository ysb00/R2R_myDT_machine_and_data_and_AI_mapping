# ============================================================
# 역할 : element_id <-> STEP 서브어셈블리 매핑 '선언'을 받아 shapes/r2r_print_3d.json 을 만든다.
#
# 왜 도구로 만드나 — 좌표를 손으로 옮겨 적지 않기 위해서다.
#   아래 MAPPING 에는 '어느 서브어셈블리인가'(이름 + 위치창)와 '왜 그렇게 판단했나'(근거)만
#   사람이 적는다. 실제 숫자(bbox)는 전부 추출 결과 CSV 에서 가져온다.
#   STEP 도면이 개정되면 extract_3d_bbox.py 를 다시 돌리고 이 스크립트만 다시 실행하면 된다.
#
# 입력 : cache/shapes/step_bbox_global.csv   (extract_3d_bbox.py 산출)
# 출력 : shapes/r2r_print_3d.json            (git 추적 — 숫자가 작고 사람이 읽어야 하므로)
#
# 실행 : python Code/tools/build_shape_3d.py
#
# 주의 : 이 파일은 '한 번만' 돌린다. 대시보드는 결과 JSON 만 읽으며 OCP 를 import 하지 않는다.
# ============================================================
import os, json, sys
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = lambda *a: os.path.join(ROOT, *[x.replace("/", os.sep) for x in a])

SRC = P("cache", "shapes", "step_bbox_global.csv")
OUT = P("shapes", "r2r_print_3d.json")

# 설비 몸통(프레임·롤러)이 들어 있는 y 범위. 제어반(CP Box)이 설비 옆으로 2 m 넘게
# 떨어져 모델링돼 있어, 유닛 외곽상자를 그대로 쓰면 화면이 제어반까지 늘어난다.
# 요소 블록에는 적용하지 않고 '배경 유닛 상자'에만 적용한다.
CONTEXT_Y_CLIP = (-900.0, 900.0)


# ------------------------------------------------------------
# [1] 매핑 선언 — 사람이 관리하는 유일한 부분
#
#   select : 어느 행을 고를지. name 접두사 + 좌표창(x/z)으로 인스턴스를 특정한다.
#            같은 부품번호가 여러 번 쓰이므로(예: 1202-1300-000 이 권출·권취 양쪽에)
#            이름만으로는 부족하고 위치창이 함께 있어야 한다.
#   evidence   : 왜 이 서브어셈블리라고 판단했는가. 나중에 재검토할 사람을 위한 기록.
#   confidence : confirmed = 부품명·구동부·참조도면·데이터가 함께 가리킴
#                ambiguous = '어느 서브어셈블리들인가'는 확실하나 요소 번호 배정이 미확정
#                estimated = 위치/구조 추론. 반증이 나오면 바꿔야 함
# ------------------------------------------------------------
MAPPING = [
    dict(element_id="UNWINDER", confidence="confirmed",
         select=[dict(name="1202-1300-000", x=(-900, -400))],
         evidence="권출 샤프트(350파이 x 668). 권취측 1202-1300-000 과 동일 부품번호가 "
                  "설비 양 끝에 대칭 배치. 같은 위치(x -660, z 290)에 "
                  "1202-1410-000 구동부의 SHDW-56C 모터플랜지가 붙어 있다."),

    dict(element_id="INFEEDER", confidence="confirmed",
         select=[dict(name="1202-2100-100", x=(-400, -100))],
         evidence="270파이 구동 롤러. 자식에 CSF-32B-50-J2-MS(하모닉드라이브 정밀감속기), "
                  "SGMJV-08A(야스카와 서보모터), SDW-80C(모터플랜지), 그리고 'web 300' "
                  "(폭 300 필름이 감긴 형상)이 모두 들어 있다. schematic 의 Infeeder "
                  "녹색원 위치(x 측정 -250 ~ -364)와도 일치."),

    dict(element_id="OUTFEEDER", confidence="confirmed",
         select=[dict(name="1202-1600-000", x=(4400, 4600))],
         evidence="120파이 구동 롤러. SHDW-56C 16x18 모터플랜지 + SPG SPI060-S-010 "
                  "기어모터가 같은 좌표에 붙어 있다. 권취 유닛에서 권취 샤프트를 제외하면 "
                  "유일한 구동 롤러이고, 바로 하류(x 4968)에 TS02 가 있어 "
                  "'아웃피더 직후'라는 태그 설명과 맞는다."),

    dict(element_id="REWINDER", confidence="confirmed",
         select=[dict(name="1202-1300-000", x=(5100, 5400))],
         evidence="권취 샤프트(350파이 x 668). 권출측과 동일 부품번호. "
                  "같은 위치에 1202-1410-000 구동부가 붙어 있다."),

    # --- 장력센서 3채널 ---
    # STEP 전체에서 로드셀 부품(1900-003/004/005/010/011)을 가진 스테이션은 '정확히 3곳'이며
    # 높이 z = 459 / 663 / 916 으로 나뉜다. 그 3곳이 TS01~03 이라는 것은 확실하다.
    # 어느 번호가 어느 높이인가는 아래와 같이 증거의 강도가 다르다.
    dict(element_id="TS01", confidence="confirmed",
         select=[dict(name="1900-000:laad cell", x=(4950, 5150), z=(850, 980))],
         evidence="로드셀 롤러 z 916 (최상단). 이름에 'laad cell' 이 그대로 있다. "
                  "결정적 근거는 데이터다 — 210런 전수에서 TS01_TENSION 만 "
                  "tension_set 과 상관 1.000 이고 rewinder_set 과는 0.000 이다. "
                  "즉 TS01 만 아웃피더 상류의 공정 장력존에 있다는 뜻이며, "
                  "이는 웹이 아직 내려오기 전인 상단 웹라인(z 916)과 일치한다. "
                  "두 참조도면도 Tension sensor #01 을 건조부 출구 상단에 표시한다."),

    dict(element_id="TS02", confidence="ambiguous",
         select=[dict(name="1910-000", x=(4900, 5050), z=(400, 520))],
         evidence="로드셀 롤러 z 459. 권취 장력존에 있는 것은 확실하다 "
                  "(TS02_TENSION 이 rewinder_set 과 상관 1.000). "
                  "다만 TS03 과의 구분은 확정되지 않았다 — 두 참조도면의 마커 '순서'는 "
                  "TS02 가 더 낮다고 하여 z 459 를 가리키지만, schematic 마커의 "
                  "'실측 위치'는 TS03 쪽을 z 459 로 가리킨다. 데이터는 두 채널 모두 "
                  "rewinder_set 상관 1.000 이라 구분에 쓸 수 없다. "
                  "여기서는 두 도면이 일치하는 '순서'를 채택했다. 확인 필요."),

    dict(element_id="TS03", confidence="ambiguous",
         select=[dict(name="1900-007:2", x=(5000, 5100), z=(600, 730))],
         evidence="로드셀 조립체 1900-000 의 감지 롤러 z 663. 권취 장력존에 있는 것은 "
                  "확실하다 (rewinder_set 과 상관 1.000). TS02 와의 번호 배정은 "
                  "미확정 — TS02 항목의 설명 참조."),

    # 웹(필름) 대표 지점. 물리적 센서 위치가 아니라 '웹이 지나가는 한 지점'이다.
    # 웹 속도와 소재 정보를 거기에 걸어 화면에서 집을 수 있게 하는 것이 목적이므로
    # confidence 는 estimated 로 둔다 (위치를 주장하지 않는다).
    dict(element_id="WEB_LINE", confidence="estimated",
         select=[dict(name="1202-2320-000", x=(2000, 2200), z=(880, 950))],
         evidence="상단 웹라인 위의 아이들 롤러(60파이 x 586, x 2105, z 914). "
                  "TS01 의 로드셀 롤러(z 916)와 같은 높이여서 같은 웹라인임이 확인된다. "
                  "설비 중앙 부근이라 다른 요소와 겹치지 않는다. "
                  "※ 웹 속도 센서가 이 롤러에 달려 있다는 뜻이 아니다 — 웹 전 구간에 "
                  "공통인 값을 걸어 둘 대표 지점으로 고른 것이다.",
         ),

    # --- 이하 보류 (2D 와 동일하게 enabled: false). 대응 센서 태그가 없다. ---
    dict(element_id="PRINT_UNIT", confidence="confirmed", enabled=False,
         select=[dict(name="12021-3000-000")],
         evidence="스크린 인쇄 유닛 서브어셈블리(부품 6,125개). 2D 도면의 좌->우 배치와 일치."),

    dict(element_id="DRY_UNIT", confidence="confirmed", enabled=False,
         select=[dict(name="1202-2200-200-R1"), dict(name="1202-2200-300-R1")],
         evidence="건조부 2기(x 2726 / 3629)를 하나의 요소로 묶었다. 2D 도면에서도 "
                  "Drying and sintering unit 한 구획이다."),

    dict(element_id="EDGE_GUIDER_01", confidence="estimated", enabled=False,
         select=[dict(name="EPC (BST", x=(400, 700))],
         evidence="EPC(BST 80Dx350Lx300C) 웹가이드. 권출 유닛 내 x 518 에 있다. "
                  "2D 도면에는 이 위치에 Edge guider 가 표기되어 있으나 "
                  "도면이 개략도라 좌표 대조는 불가능해 estimated 로 둔다."),
]

# 배경으로 깔 유닛 외곽상자 — 요소만 띄우면 공간 감각이 없어 클릭 대상을 찾기 어렵다.
CONTEXT = [
    dict(unit="U1", name="Unwinding unit", select=[dict(name="1202-2100-000")]),
    dict(unit="U2", name="Screen printing unit",
         select=[dict(name="12021-3000-000"), dict(name="UV assy"), dict(name="1202-2400-000")]),
    dict(unit="U3", name="Drying and sintering unit",
         select=[dict(name="1202-2200-200-R1"), dict(name="1202-2200-300-R1")]),
    dict(unit="U4", name="Rewinding unit",
         select=[dict(name="1202-1000-000"), dict(name="TENSION ROLLER")]),
]


# ------------------------------------------------------------
# [2] 선택자 -> bbox
# ------------------------------------------------------------
def pick(df, sel):
    # 역할: 선택자 하나에 해당하는 행들을 고른다. 같은 이름의 조각이 여러 행으로
    #       흩어져 있는 경우(EPC 처럼)가 있어 '합집합'을 전제로 돌려준다.
    m = df[df["name"].astype(str).str.startswith(sel["name"])]
    for ax in ("x", "y", "z"):
        if sel.get(ax):
            lo, hi = sel[ax]
            m = m[(m[f"{ax}_center"] >= lo) & (m[f"{ax}_center"] <= hi)]
    return m


def bbox_of(df, selects, label, clip_y=None):
    # 역할: 선택자 목록의 합집합 bbox. 하나라도 비면 즉시 실패시킨다 —
    #       조용히 빈 상자를 만들면 나중에 화면에서야 이상을 알아채게 된다.
    parts = []
    for sel in selects:
        m = pick(df, sel)
        if m.empty:
            sys.exit(f"[실패] {label}: 선택자에 맞는 행이 없음 -> {sel}")
        parts.append(m)
    m = pd.concat(parts)
    b = dict(
        x_min=float(m["x_min"].min()), x_max=float(m["x_max"].max()),
        y_min=float(m["y_min"].min()), y_max=float(m["y_max"].max()),
        z_min=float(m["z_min"].min()), z_max=float(m["z_max"].max()),
    )
    clipped = False
    if clip_y:
        lo, hi = clip_y
        if b["y_min"] < lo or b["y_max"] > hi:
            clipped = True
            b["y_min"], b["y_max"] = max(b["y_min"], lo), min(b["y_max"], hi)
    out = {k: round(v, 1) for k, v in b.items()}
    out["n_rows"] = int(len(m))
    out["source_names"] = sorted(set(m["name"].astype(str)))[:4]
    if clipped:
        out["y_clipped"] = True
    return out


def main():
    if not os.path.exists(SRC):
        sys.exit(f"{SRC} 없음. 먼저 python Code/tools/extract_3d_bbox.py 를 실행하세요.")
    df = pd.read_csv(SRC, encoding="utf-8-sig")
    print(f"[1] {SRC} {len(df)}행 로드")

    elements = []
    for mp in MAPPING:
        b = bbox_of(df, mp["select"], mp["element_id"])
        elements.append({
            "element_id": mp["element_id"],
            "enabled": mp.get("enabled", True),
            "confidence": mp["confidence"],
            "bbox": {k: b[k] for k in ("x_min", "x_max", "y_min", "y_max", "z_min", "z_max")},
            "center": [round((b["x_min"] + b["x_max"]) / 2, 1),
                       round((b["y_min"] + b["y_max"]) / 2, 1),
                       round((b["z_min"] + b["z_max"]) / 2, 1)],
            "size": [round(b["x_max"] - b["x_min"], 1),
                     round(b["y_max"] - b["y_min"], 1),
                     round(b["z_max"] - b["z_min"], 1)],
            "step_names": b["source_names"],
            "evidence": mp["evidence"],
        })
        c = elements[-1]["center"]
        print(f"    {mp['element_id']:<16} {mp['confidence']:<9} "
              f"center=({c[0]:8.1f},{c[1]:7.1f},{c[2]:7.1f})  "
              f"size={elements[-1]['size']}  rows={b['n_rows']}")

    context = []
    for cx in CONTEXT:
        b = bbox_of(df, cx["select"], cx["unit"], clip_y=CONTEXT_Y_CLIP)
        context.append({
            "unit": cx["unit"], "name": cx["name"],
            "bbox": {k: b[k] for k in ("x_min", "x_max", "y_min", "y_max", "z_min", "z_max")},
            "y_clipped": bool(b.get("y_clipped", False)),
        })
        print(f"    [배경] {cx['unit']} {cx['name']:<26} "
              f"x {b['x_min']:7.0f}~{b['x_max']:7.0f}"
              + ("   (y 클리핑)" if b.get("y_clipped") else ""))

    # 설비 전체 외곽 — 카메라 초기 범위 계산에 쓴다
    allb = [e["bbox"] for e in elements] + [c["bbox"] for c in context]
    extent = {
        "x_min": min(b["x_min"] for b in allb), "x_max": max(b["x_max"] for b in allb),
        "y_min": min(b["y_min"] for b in allb), "y_max": max(b["y_max"] for b in allb),
        "z_min": min(b["z_min"] for b in allb), "z_max": max(b["z_max"] for b in allb),
    }

    doc = {
        "_comment": [
            "역할: 3D 형상 정의. element_id 를 STEP 어셈블리의 바운딩박스에 연결한다 (A안 - 블록 3D).",
            "생성: Code/tools/build_shape_3d.py (선언) + Code/tools/extract_3d_bbox.py (좌표).",
            "손으로 고치지 말 것 — 매핑을 바꾸려면 build_shape_3d.py 의 MAPPING 을 고치고 다시 실행한다.",
            "좌표계: STEP 전역좌표 mm. x = 웹 진행방향(권출 -> 권취), y = 설비 폭, z = 높이.",
            "element_id 는 2D(shapes/r2r_print_2d.json)와 동일하다. 태그·AI 연결은 그대로 재사용된다.",
            "confidence=estimated 인 요소는 위치 추론이므로 대시보드에서 따로 표시한다.",
        ],
        "shape_id": "r2r_print_3d",
        "equipment_id": "R2R_PRINT_01",
        "kind": "bbox_blocks",
        "units": "mm",
        "axes": {"x": "웹 진행방향", "y": "설비 폭", "z": "높이"},
        "source": {
            "step": "Machine_information_R2R_printing/3D design diagram/"
                    "R2R SCREEN PRINTER TOTAL ASSY_2026.02.26.stp",
            "bbox_cache": "cache/shapes/step_bbox_global.csv",
            "note": "전역좌표는 TopLoc_Location 을 루트부터 누적해 복원했다. "
                    "부모-자식 포함관계 10,501건 전수 검증에서 위반 0건.",
        },
        "extent": {k: round(v, 1) for k, v in extent.items()},
        "context": context,
        "elements": elements,
    }

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print(f"\n[2] -> {OUT}  (요소 {len(elements)}개 / 배경 {len(context)}개)")


if __name__ == "__main__":
    main()

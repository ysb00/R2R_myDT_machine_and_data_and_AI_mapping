# R2R 인쇄 설비 디지털트윈 — 매핑 스키마 및 AI 모델 규격 (v1)

작성 2026-11-30 · 대상 설비 `R2R_PRINT_01` (R2R 스크린 프린터)

---

## 1. 목적과 범위

도면 기반 **디지털 형상** 위에 **센서 태그**와 **AI 모델**을 붙이는 구조를 정의한다.
본체(형상·태그·대시보드)는 한 번 만들고, AI 모델은 그 위에 하나씩 추가한다.

**v1 범위** — R2R 인쇄 설비 1대, 2D 형상 + 3D 블록 형상, 보유 데이터 1종(210런),
AI 모델 0개(슬롯만 구현).
**범위 밖** — 3D 실제 메시(B안), 2차전지 공정, 실설비 제어 되먹임.

Kritzinger et al. 분류 기준 현재 단계는 **Digital Shadow**다(실측 → 디지털 단방향).
Kp/Ki 최적화 결과가 설비로 되먹여질 때 Digital Twin이 되며, 그 경계는 의도적으로 넘지 않았다.

---

### 1.1 실행 환경

conda env `exp-tension` (Python 3.11) 에 설치해 사용 중이다.

| 용도 | 패키지 | 버전 |
|---|---|---|
| 대시보드 | `dash` / `plotly` | 4.5.2 / 7.2.0 |
| 데이터 | `pandas` / `openpyxl` / `pyarrow` | 3.0.3 / 3.1.5 / 26.0.1 |
| 그림 | `matplotlib` | (기설치) |
| 3D STEP | `cadquery-ocp` (OCP) / `vtk` | 8.0.1.1.0 / 9.6.2 |
| 모델 | `torch` / `scikit-learn` / `scipy` | (기설치) |

matplotlib 으로 한글이 들어간 그림을 그릴 때는 `font.family = "Malgun Gothic"` 을 지정한다
(기본 DejaVu Sans 에는 한글 글리프가 없어 깨진다).

### 1.2 실행

```bash
python Code/tools/build_cache.py     # 원본 xlsx -> parquet 캐시 (데이터가 바뀌었을 때만)
python Code/app.py                   # http://127.0.0.1:8050
```

보조 도구 (필요할 때만)

```bash
python Code/tools/extract_hotspots.py   # pptx -> 2D 요소 좌표 재추출
python Code/tools/verify_shapes.py      # 2D 좌표를 도면에 겹쳐 그려 확인

python Code/tools/extract_3d_bbox.py    # STEP -> 전역좌표 bbox 캐시 (1회성, 86초/3.1GB)
python Code/tools/build_shape_3d.py     # 매핑 선언 -> shapes/r2r_print_3d.json
python Code/tools/verify_shape_3d.py    # 3D 배치를 2D 와 대조 + 측면도/평면도 그림

python Code/tools/spike_step_3d.py      # (기록용) 3D 가능성 스파이크. 재실행할 일 없음
```

3D 관련 세 개는 **설계가 바뀔 때만** 돌린다. 대시보드는 `shapes/r2r_print_3d.json` 만
읽으므로 `app.py` 에는 OCP 의존성이 없고 기동 시간도 2D 때와 같다.
매핑을 바꾸려면 `build_shape_3d.py` 의 `MAPPING` 을 고치고 다시 실행한다
(JSON 을 직접 손대지 않는다 — 좌표를 손으로 옮겨 적지 않기 위한 장치다).

---

## 2. 핵심 원칙 — `element_id`

`element_id`는 **형상·태그·AI 세 가지를 잇는 유일한 공통 키**다.

```
config/line.yaml      element_id 정의 (권위 있는 출처)
        │
        ├─→ shapes/r2r_print_2d.json   element_id → 도면 클릭 좌표
        ├─→ config/tags.csv            element_id → 센서 태그 (1:N, 0개 허용)
        └─→ config/models.yaml         element_id → AI 모델 (N:M)
```

한 번 정한 `element_id`는 바꾸지 않는다. 바꾸면 세 파일을 함께 고쳐야 한다.

**설계상 허용하는 비대칭** — 요소와 태그는 1:1이 아니다.
- 태그가 **0개**인 요소가 있다 (Edge guider, Deionizer 등 — 센서 미설치)
- 요소에 귀속되지 않고 **설비 레벨**에 붙는 태그가 있다 (웹 속도, 필름 진행 길이)

---

## 3. 파일 구조

```
myDT/
├─ Code/
│   ├─ app.py                       대시보드 (모델·데이터 추가 시 수정하지 않는다)
│   ├─ tools/
│   │   ├─ extract_hotspots.py      pptx → 2D 요소 좌표 추출
│   │   ├─ verify_shapes.py         2D 좌표 검증 그림
│   │   ├─ build_cache.py           xlsx → parquet 캐시 + 전수 검증 + 열 수집현황
│   │   ├─ extract_3d_bbox.py       STEP → 전역좌표 bbox (TopLoc 누적 + 포함관계 검증)
│   │   ├─ build_shape_3d.py        매핑 선언 → r2r_print_3d.json  ← 3D 매핑은 여기서 고친다
│   │   ├─ verify_shape_3d.py       3D 배치를 2D 와 대조 + 측면도/평면도
│   │   └─ spike_step_3d.py         3D STEP 가능성 실측 (일회성, 기록용)
│   └─ models/
│       └─ _template/               모델 규격 템플릿 (복사해서 사용)
├─ config/
│   ├─ line.yaml       라인 → 설비 → 요소 계층 (shape_2d / shape_3d 연결)
│   ├─ tags.csv        요소 ↔ 센서 태그 ↔ 원본 열이름 (사람이 관리)
│   ├─ datasets.yaml   데이터 소스 + factors (목록 구조)
│   └─ models.yaml     요소 ↔ AI 모델 레지스트리
├─ shapes/
│   ├─ r2r_print_2d.json            배경 도면 + 클릭 좌표
│   └─ r2r_print_3d.json            STEP 바운딩박스 블록 (생성물 — 직접 수정 금지)
├─ docs/
├─ outputs/                         ← 검증 리포트·그림 (git 추적 안 함)
├─ cache/                           ← 캐시 + 열 수집현황 (git 추적 안 함)
├─ Data/                            ← 비공개
└─ Machine_information_R2R_printing/ ← 비공개
```

**대시보드 구성** (`Code/app.py`)

| 영역 | 내용 | 무엇으로 결정되나 |
|---|---|---|
| 데이터셋 선택 | 실험 종류 전환 | `datasets.yaml` |
| 설비 형상 | 요소 클릭. **3색 구분** — 실측 센서값 있음(빨강) / 설정값만(주황) / 태그 없음(회색). 파란 링 = 이번 실험의 조작 변수. **마우스를 올리면 그 위치의 태그 목록과 원본 열 이름이 뜬다** | `shapes/`, `tags.csv`, `column_stats.csv`, `factors` |
| └ **2D / 3D 토글** | 같은 `element_id` 를 쓰므로 전환해도 선택 상태·패널 연동이 그대로 유지된다. 3D 는 STEP 실제 바운딩박스(mm). 마름모 마커 = 매핑 미확정 요소 | `r2r_print_2d.json` / `r2r_print_3d.json` |
| 선택 요소 · 센서 태그 | `panel=sensor` 태그. 행 클릭 가능. **출처 배지**(계측 / 전문가 라벨) 표시 | `tags.csv` |
| └ 설정·제어·소재 (접이식) | 그 요소의 `panel=setting` 상수값을 현재 런 기준으로 펼쳐 본다. 예) Rewinder → `RW_KP`/`RW_KI`/`RW_KD`, `WEB_LINE` → 필름 종류·폭·두께. 개수가 많아 기본은 접어 둔다 | `tags.csv` + 현재 런 |
| 태그 상세 | 원본 열 이름 · 파일 경로 · 캐시 열 · 출처 · 통계 · 현재 런 값 | `tags.csv` + `column_stats.csv` |
| AI 모델 | 요소에 바인딩된 모델. 0개여도 정상 동작 | `models.yaml` |
| 런 선택 | `factors` 개수만큼 드롭다운 **동적 생성** | `datasets.yaml` |
| 데이터 수집 현황 탭 | 조건 커버리지 + 원본 열 전부 + 매핑 + 출처 + 수집 상태 | `tags.csv` + `column_stats.csv` |
| 런 설정 · 소재 탭 | `panel=setting` 상수값. 조작 변수는 파란 테두리 | `tags.csv` + `factors` |

조건 격자(히트맵) 탭은 제거했다. 용도가 ① 조건 조합 누락 확인 ② 경향 파악 ③ AI 예측 대비
실측 비교였는데, ②는 시계열로 충분하고 ③은 모델이 붙은 뒤의 이야기다. ①만 남겨
'데이터 수집 현황' 탭 상단의 **조건 커버리지** 한 줄로 대체했다. ③이 필요해지면 되살린다.

---

## 4. 형상 정의

배경 이미지는 `2D_components.pptx` 슬라이드 1의 컬러 렌더본(1481×481 px)이다.
요소 좌표는 pptx **지시선 화살표의 끝점**에서 기계적으로 추출했다(`extract_hotspots.py`).
슬라이드의 그림 종횡비와 실제 이미지 종횡비가 3.08로 일치해 좌표 변환이 정확함을 확인했다.
(슬라이드 2는 그림이 슬라이드에서 찌그러져 있어 1.65 vs 2.63으로 불일치 — 사용하지 않음)

배경 이미지는 비공개 도면에서 파생되므로 `cache/shapes/` 아래에 두고 git 추적하지 않는다.

| element_id | 이름 | 좌표(px) | v1 |
|---|---|---|:--:|
| `UNWINDER` | Unwinder | (56, 330) | O |
| `INFEEDER` | In-feeder | (155, 210) | O |
| `OUTFEEDER` | Out-feeder | (1232, 352) | O |
| `REWINDER` | Rewinder | (1441, 321) | O |
| `TS01` | Tension sensor #01 (건조부 출구/상단 웹라인) | (1398, 213) | O |
| `TS02` | Tension sensor #02 (아웃피더 직후) | (1256, 401) | O |
| `TS03` | Tension sensor #03 (리와인더 직전) | (1353, 322) | O |
| `WEB_LINE` | 웹 (필름 구간) — 상단 웹라인 위 대표 지점 | (870, 209) | O |
| `EDGE_GUIDER_01/02`, `EDGE_SENSOR_01/02`, `DEIONIZER`, `PRINT_UNIT`, `DRY_UNIT` | — | — | 보류 |

장력센서 번호는 `schematic of r2r machine.png` 및 `diagram of the web transporting units.png`
두 참조 도면의 배치와 일치하도록 배정했다.

**3D 전환 — 완료.** `line.yaml` 의 `shape_3d` 에 `r2r_print_3d` 를 넣은 것이 전부다.
`element_id` 를 그대로 재사용하므로 태그·모델 연결은 건드리지 않았다. 설계 의도대로
동작한 셈이다. 3D 좌표와 매핑 근거는 §4.4 에 있다.

STEP 파일(457 MB, AP214)의 어셈블리 트리를 전수 조사한 결과는 다음과 같다.

| 항목 | 값 |
|---|---|
| PRODUCT / PRODUCT_DEFINITION | 9,926 / 9,907 |
| 조립 관계(NEXT_ASSEMBLY_USAGE_OCCURRENCE) | 13,505 |
| 트리 최대 깊이 | 8 |
| 최상위 | `1202-0000-000-R3(TOTAL ASSY)` + 별도 브랜치 `TENSION ROLLER` |
| 부피 큰 서브어셈블리 | `12021-3000-000`(6,125) · `1202-1000-000`(2,502) · `1202-2100-000`(2,474) · `1202-2200-200-R1`(308) · `1202-2200-300-R1`(279) · `1202-2400-000`(180) · `UV assy`(38) |

### 4.1 3D 스파이크 실측 결과

`Code/tools/spike_step_3d.py` 로 실제 로드해 측정했다 (OCP / OpenCASCADE 8.0.1).

| 단계 | 소요 | 메모리 |
|---|---|---|
| `STEPCAFControl_Reader.ReadFile` | 15 s | 2.1 GB |
| `Transfer` (XCAF 문서로) | 71 s | 3.1 GB |
| 서브어셈블리 bbox 추출 (4,150개) | 수 초 | 3.1 GB |

**전체 90초 / 3.1 GB로 완전히 로드된다.** 가장 컸던 불확실성은 해소되었다.

전역 좌표로 추출한 상위 서브어셈블리는 2D 도면의 좌→우 배치와 정확히 일치한다.

| X 중심 (mm) | 서브어셈블리 | 부품 수 | 대응 유닛 |
|---|---|---|---|
| −90 | `1202-2100-000` | 1,826 | Unwinding unit |
| 1,218 | `12021-3000-000` | 6,125 | Screen printing unit |
| 1,935 | `UV assy` | 38 | UV 경화 |
| 2,726 | `1202-2200-200-R1` | 308 | Drying unit 1 |
| 3,629 | `1202-2200-300-R1` | 279 | Drying unit 2 |
| 4,810 | `1202-1000-000` | 1,817 | Rewinding unit |
| 5,044 | `1900-000:laad cell` | 34 | 장력센서 (로드셀) |
| 5,136 | `TENSION ROLLER` | 7 | 장력 롤러 |

이름에도 `1202-1100-000(REW FRAME ASSY)`, `1202-2100-109(Unwinder Frame Bottom Assy)`,
`Unwinder CP Box`, `REWINDER CP BOX` 등이 있어 **이름과 위치로 교차검증**이 가능하다.
부품 1,252개를 수동 분류할 필요는 없다.

**제약 1 — 좌표계.** depth 1(루트의 직속 자식) 좌표만 전역이고, depth 2 이하는 부모
어셈블리 기준 로컬 좌표다. 예: `REW FRAME ASSY`가 X≈0으로 나온다. 하위 레벨까지 쓰려면
컴포넌트 변환(`TopLoc_Location`)을 누적해야 한다.

**제약 2 — OCP 8.x API.** 버전마다 심볼이 다르다. 실측으로 확인한 것:
`TDF_LabelSequence` → `OCP.collections.Sequence_TDF_Label`,
`Bnd_Box.Get()` → `CornerMin()/CornerMax()`, `TopoDS.Face_s` → `TopoDS.Face`,
그리고 자식 탐색은 컴포넌트 라벨이 아니라 `GetReferredShape_s` 로 얻은 **참조 라벨**로 내려가야 한다.

### 4.2 테셀레이션 실측 — 진짜 병목은 여기다

거친 설정(linear deflection 5.0 mm)으로 측정했다.

| 서브어셈블리 | 부품 | 면 | 삼각형 | 생성 시간 |
|---|---:|---:|---:|---:|
| `1202-2100-000` (Unwinding) | 1,826 | 46,549 | **1,528,931** | 4 s |
| `1202-1000-000` (Rewinding) | 1,817 | 33,563 | **1,111,924** | 2 s |
| `1202-2400-000` | 148 | 7,760 | 288,663 | 1 s |
| 합계 (전체의 약 38 %) | 3,791 | 87,872 | **2,929,518** | 7 s |

전체 9,907개 부품 기준으로 외삽하면 **600만~800만 삼각형** 수준이다 *(외삽값 — 확인 필요)*.

**생성은 빠르다(7초). 문제는 렌더링과 전송이다.**

- plotly `Mesh3d` 의 현실적 한계는 수십만 삼각형이다. 800만은 불가능하다.
- plotly 는 메시를 **JSON 으로 직렬화해 브라우저로 보낸다.** 삼각형당 바이너리는 약 20 B
  (정점 float32 3개 + 인덱스 int32 3개)지만 JSON 은 그 몇 배가 된다. 800만 삼각형이면
  전송량이 수백 MB가 되어 페이지가 열리지 않는다.
- 따라서 **어떤 경로로 가든 간략화는 필수**다. 간략화하면 용량 문제도 같이 해결된다.

간략화 수단: deflection 을 20~50 mm 로 키우기 / 작은 부품(볼트·베어링 등) 제외 /
요소 단위로 병합. 그래도 부족하면 `dash-vtk`(0.0.9, 미설치 / `vtk` 는 설치됨)로 교체한다.

### 4.3 디스크 용량

| 항목 | 크기 | 비고 |
|---|---:|---|
| `OCP` (OpenCASCADE 바인딩) | 101.1 MB | conda env 에 설치됨 |
| `vtkmodules` | 48.6 MB | cadquery-ocp 의존성 |
| 프로젝트 `cache/` | 5.4 MB | parquet + 배경 이미지 |
| 프로젝트 `outputs/` | 1.3 MB | 검증 리포트·그림 |
| `Code/` + `config/` + `shapes/` + `docs/` | < 0.2 MB | git 추적 대상 전부 |
| (기존) `Data/` | 36.9 MB | 비공개 |
| (기존) 도면 폴더 | 439.2 MB | 비공개, STEP 457 MB 포함 |

3D 메시 캐시를 추가할 경우 예상치:

| 방식 | 삼각형 | 캐시 크기 |
|---|---:|---:|
| A안 — 바운딩박스 블록 | 요소당 12 (총 ~170) | 수십 KB |
| B안 — 간략 메시 (deflection 30~50 mm + 소형 부품 제외) | 20~50만 | 4~10 MB |
| B안 — 정밀 메시 (deflection 5 mm) | 600~800만 | 120~200 MB |

정밀 메시도 원본 STEP(457 MB)보다는 작다. 그리고 **메시 캐시는 `cache/` 아래에 두어
git 추적에서 제외**하므로 저장소 용량에는 전혀 영향이 없다.

### 4.4 3D 구현 — **A안(블록 3D) 완료** (2026-12-01)

2026-11-30 에 다음 작업 1순위로 둔 3D 형상을 **A안으로 구현했다.** 2D는 그대로 두고
대시보드 상단 토글로 공존시킨다. `element_id` 가 2D와 같으므로 태그·AI 연결은
한 줄도 고치지 않았다.

| 산출물 | 내용 |
|---|---|
| `Code/tools/extract_3d_bbox.py` | STEP → 전역좌표 bbox (1회성, 86초 / 3.1 GB) |
| `cache/shapes/step_bbox_global.csv` | 서브어셈블리 10,503개의 전역 bbox (git 추적 안 함) |
| `Code/tools/build_shape_3d.py` | 매핑 **선언** → `shapes/r2r_print_3d.json` 생성 |
| `shapes/r2r_print_3d.json` | 요소 10개 + 배경 유닛 4개 (git 추적, 약 9 KB) |
| `Code/tools/verify_shape_3d.py` | 2D↔3D 순서 교차검증 + 측면도/평면도 그림 |

**대시보드는 JSON만 읽는다.** `app.py` 는 OCP 를 import 하지 않으므로 기동 시간은
2D 때와 같다. 블록 전체가 삼각형 132개라 렌더 비용도 사실상 0이다.

#### 전역좌표 복원

스파이크의 가장 큰 제약이던 "depth 2 이하는 로컬 좌표" 문제를 해결했다.
`TopoDS_Shape.Moved(loc)` 가 location 을 `loc * 기존location` 으로 **앞에서** 곱한다는 성질을
이용해, 루트부터 변환을 누적하며 내려간다.

```python
g = shp.Moved(parent_loc)        # 이 시점에서 g 는 전역 좌표
walk(ref_label(c), g.Location(), depth + 1)   # 그 결과가 다음 레벨의 누적 변환
```

검증은 **부모-자식 포함관계 전수 검사**로 했다. 자식 bbox 는 부모 bbox 안에 들어가야 하고,
로컬 좌표가 섞이면 이 조건이 깨진다. `1202-1100-000(REW FRAME ASSY)` 가 X≈0 에서
**4720.5** 로 바로잡혔고, **10,501건 중 위반 0건**이다.

> 같은 부품번호가 한 부모 아래 여러 번 들어가므로(예: 롤러 `1202-1200-000` 이 권취부에 5개)
> 경로 문자열로는 인스턴스를 구분할 수 없다. `uid`/`parent_uid` 로 트리를 명시적으로
> 기록해야 검증이 성립한다. 처음에 이걸 빼먹어 위반 1,812건이 나왔는데, 전부 허위였다.

#### element_id ↔ STEP 매핑

| element | 서브어셈블리 | 중심 (X, Y, Z) mm | 근거 |
|---|---|---|---|
| `UNWINDER` | `1202-1300-000` | (−660, 0, 290) | 권취측과 **동일 부품번호가 설비 양 끝에 대칭**. 같은 좌표에 `SHDW-56C` 모터플랜지 |
| `INFEEDER` | `1202-2100-100` | (−250, 131, 819) | 자식에 `CSF-32B-50`(하모닉드라이브) + `SGMJV-08A`(야스카와 서보) + **`web 300`**(폭 300 필름) |
| `OUTFEEDER` | `1202-1600-000` | (4500, 0, 296) | `SHDW-56C 16x18` + `SPG SPI060-S-010` 기어모터. 권취부 유일 구동롤 |
| `REWINDER` | `1202-1300-000` | (5256, 0, 290) | 권출측과 동일 부품번호 |
| `TS01` | `1900-000:laad cell` | (5044, 0, 916) | 아래 설명 |
| `TS02` | `1910-000` | (4968, 0, 459) | 번호 배정 미확정 |
| `TS03` | `1900-007:2` | (5054, 0, 663) | 번호 배정 미확정 |
| `WEB_LINE` | `1202-2320-000` | (2105, 0, 914) | 상단 웹라인 위 아이들 롤러. TS01 로드셀(z 916)과 같은 높이라 같은 웹라인임이 확인된다. **물리적 센서 위치가 아니라 대표 지점**이므로 `estimated` |

보류 요소 3개(`PRINT_UNIT`, `DRY_UNIT`, `EDGE_GUIDER_01`)도 함께 넣어 두었다(`enabled: false`).

**장력센서 3채널.** STEP 전체에서 로드셀 부품(`1900-003/004/005/010/011`)을 가진
스테이션은 **정확히 3곳**이고 높이가 z = 459 / 663 / 916 으로 갈린다. 그 3곳이
TS01~03 이라는 것은 확실하다. 번호 배정은 증거 강도가 다르다.

`TS01 = z 916` 은 **데이터가 확정했다.** 210런 전수에서

| 채널 | `tension_set` 상관 | `rewinder_set` 상관 |
|---|---:|---:|
| `TS01_TENSION` | **1.000** | 0.000 |
| `TS02_TENSION` | −0.001 | **1.000** |
| `TS03_TENSION` | 0.000 | **1.000** |

아웃피더가 공정 장력존과 권취 장력존을 분리하므로, `tension_set` 에만 반응하는
TS01 은 아웃피더 **상류**에 있어야 한다. 웹이 아직 내려오기 전인 상단 웹라인(z 916)이
바로 그 자리다. 두 참조도면이 TS#01 을 건조부 출구 상단에 그린 것과도 맞는다.

`TS02` / `TS03` 은 **구분되지 않았다.** 둘 다 `rewinder_set` 과 상관 1.000 이라 데이터로는
가를 수 없고, 도면 증거가 서로 어긋난다.

- 두 참조도면의 마커 **순서**: TS#03 이 TS#02 보다 위 → TS03 = 663, TS02 = 459
- schematic 마커의 **실측 위치**: TS#03 마커가 z 459 로드셀에 20 mm 이내로 떨어짐 → TS03 = 459

후자는 신뢰도가 낮다고 판단했다. 같은 도면의 TS#02 마커가 로드셀이 **없는** 아이들 롤러
(x 4580, z 158) 위에 찍혀 있어, 마커 위치를 거리로 쓰는 것 자체가 성립하지 않는다.
그래서 두 도면이 일치하는 '순서'를 채택하고 **`confidence: ambiguous`** 로 표시했다.
대시보드에서 마름모 마커로 구분되며 호버하면 사유가 뜬다. (§8 확인 필요 목록)

#### 교차검증

`verify_shape_3d.py` 는 2D 도면(pptx 지시선에서 추출, 3D와 완전히 독립)과 순서를 대조한다.
개략도라 '거리'는 못 믿으므로 '순서'만 본다.

- **좌우(웹 진행방향) 순서 — 쌍 21개 중 위반 0건.** 매핑이 2D 배치와 일치한다.
- 상하 순서 — 위반 3건, **전부 TS02 관련**. 도구가 공통 요소를 자동으로 짚어 준다.
  2D pptx 가 TS02 를 권출·권취·아웃피더보다 아래에 그렸으나 실제 z 459 는 이들(290/296)보다
  위다. schematic 에서도 같은 왜곡이 확인되므로 매핑 오류가 아니라 개략도의 한계로 본다.
  이 때문에 상하 불일치는 실패가 아니라 경고로 보고한다.

#### 다음 단계 — B안 (미착수)

블록을 실제 간략 메시로 교체한다. `element_id` 와 연결 구조가 같으므로 `app.py` 의
렌더 부분만 바뀐다. 공수의 대부분은 메시 간략화와 렌더 성능 튜닝이고 여기가 가장 불확실하다
(§4.2 — plotly `Mesh3d` 한계 수십만 삼각형, 부족하면 `dash-vtk` 로 교체).

---

## 5. 태그 정의

**원칙 — 선언과 사실을 분리한다.**

| 파일 | 성격 | 누가 고치나 |
|---|---|---|
| `config/tags.csv` | 사람이 관리하는 **매핑 선언** (어느 요소, 어느 원본 열, 단위, 어디 표시) | 사람 |
| `cache/<ds>/column_stats.csv` | 데이터에서 **계산된 사실** (변동/상수, 결측, 범위) | `build_cache.py` |

"이 태그가 시계열인가 상수인가"는 선언하지 않는다. 데이터가 결정한다.

`tags.csv` 컬럼: `tag_id, element_id, name_ko, source_column, unit, kind, panel, sample_hz, note`

- `source_column` — 원본 엑셀의 열 이름 **문자 그대로**. 캐시 생성 시 `tag_id`로 바꿔 저장한다.
- `panel` — 대시보드 표시 위치. `sensor`(센서 패널) / `setting`(런 설정·소재 탭) / `none`(내부)
- `kind` — **값의 출처**. 아래 구분이 이 스키마에서 가장 중요한 축이다.

| `kind` | 의미 | 주의 |
|---|---|---|
| `measured` | 설비가 측정한 값 | |
| `label` | **사람(전문가)이 직접 지정한 값** | 계측값이 아니다. **AI 학습의 정답(ground truth) 후보** |
| `setpoint` | 설정 목표값 | 런 내 상수 |
| `setting` | 제어 파라미터 | 런 내 상수 |
| `meta` | 소재·런 메타데이터 | |
| `time` | 시간축 | 내부용 |
| `superseded` | 미사용 (다른 태그로 대체됨) | 원본에는 있으나 쓰지 않음 |
| `unknown` | 출처 미확인 | 확인 필요 |

`measured`와 `label`을 섞으면 안 된다. 예를 들어 전문가 라벨을 입력 피처로 넣고 그 라벨을
맞히는 모델을 학습하면 아무 의미가 없다. 대시보드는 센서 패널에서 출처 배지로 둘을 구분한다.

**원본 36개 열을 전부 등록한다.** 제외하지 않는다 — 대시보드의 '데이터 수집 현황' 탭에서
무엇이 수집되고 무엇이 비어 있는지 전부 보여야 하기 때문이다.

**요소에 붙지 않는 값은 요소로 승격시킬 수 있다.** 웹 속도(`WEB_SPEED_ACT`)와 소재 정보
(`FILM_KIND`·`FILM_WIDTH`·`FILM_THICKNESS`)는 특정 기계부품이 아니라 *흘러가는 필름*의
속성이라 설비 레벨에 두었는데, 그러면 "요소를 하나도 선택하지 않은 상태"에서만 보여
화면에서 찾기 어려웠다. 그래서 상단 웹라인 위의 한 지점을 `WEB_LINE` 요소로 만들어
거기에 걸었다. 센서가 물리적으로 그 자리에 있다는 주장이 아니므로 3D `confidence` 는
`estimated` 이고, 호버하면 그 사실이 표시된다.

| panel | 개수 | 내용 |
|---|---|---|
| `sensor` | 7 | 장력 3채널, 웹 속도 실측, 롤 직경, 필름 진행 길이 (계측 6) + `TRIGGER_4` (전문가 라벨 1) |
| `setting` | 24 | PID 게인, 각 축 속도·가감속, 장력/속도 설정값, 필름 종류·폭·두께 |
| `none` | 5 | 타임스탬프, 엑셀 행 인덱스, `TRIGGER_1`·`TRIGGER_2` (미사용), `RUN_MODEL` |

`RUN_MODEL`(원본 `Model` 열, 예 `Test-23.12.18`)은 설비 조건이 아니라 파일 메타라
`panel=none` 으로 두어 설정 패널에서 뺐다. **행을 지우지는 않는다** — '데이터 수집 현황'
탭에는 원본 열이 전부 보여야 하기 때문이다. 표시에서 빼는 것과 등록에서 빼는 것은 다르다.

**Trigger 계열 처리** — 원본에 `Trigger`, `Trigger 2`, `Trigger 4` 세 열이 있다.
셋 다 설비 계측값이 아니라 **전문가가 직접 지정한 구간 라벨**이며,
**번호가 가장 큰 것(`Trigger 4`)만 사용**하고 나머지는 `superseded`로 둔다.
행을 지우지 않는 이유는 '데이터 수집 현황' 탭에서 원본에 존재한다는 사실이 보여야 하기 때문이다.
라벨 값 0~2 각각의 의미는 **확인 필요**.

**전수 검증으로 드러난 사실 (210런)**

| 태그 | 사실 |
|---|---|
| 시계열 판정 | 11개 (TS01~03, 롤 직경, 웹 속도, 진행 길이, Trigger 3종, 타임스탬프, 행 인덱스) |
| `TRIGGER_2` | 1개 런에서 **열 자체가 없음**, 5개 런에서는 상수 |
| `TRIGGER_4` | 5개 런에서 상수 (값 0~2) |
| 미선언 열 | 없음 (원본 36개 열이 모두 `tags.csv`에 등록됨) |

`TRIGGER_4`는 전문가 라벨이므로 **모델 ①(정상/과도 구간 autolabeling)의 정답으로 바로 쓸 수 있다.**
다만 라벨 값 0/1/2가 각각 무엇을 뜻하는지는 확인이 필요하다.

원본 열 이름 `Film ÁøÇà ±æÀÌ (M)`는 엑셀 저장 시 한글이 깨진 것(cp949)으로,
`tags.csv`에 **깨진 문자 그대로** 적어 매칭하고 `tag_id`는 ASCII(`FILM_LENGTH`)로 둔다.

---

## 6. 데이터셋과 캐시

`config/datasets.yaml`은 **목록 구조**다. 데이터 종류가 늘어나면 항목만 추가하면 되고
`app.py`와 `build_cache.py`는 고치지 않는다.

### 6.1 factors — 실험 설계의 추상화

실험마다 바꾸는 인자가 다르다. 실험1은 장력/리와인더/속도 3개, 실험2는 Kp/Ki 2개다.
이것을 `factors` 목록으로 선언하면 대시보드가 런 선택 UI를 **동적으로** 만든다.

```yaml
# 실험 1
factors:
  - {key: tension_set,  short: T,  name: 필름 장력 설정,   tag_id: FILM_TENSION_SET, unit: kg}
  - {key: rewinder_set, short: R,  name: 리와인더 장력 설정, tag_id: RW_TENSION_SET,   unit: kg}
  - {key: speed_set,    short: V,  name: 웹 속도 설정,      tag_id: WEB_SPEED_SET,    unit: mm/s}
# 실험 2
factors:
  - {key: kp, short: KP, name: 리와인더 Kp, tag_id: RW_KP, unit: "-"}
  - {key: ki, short: KI, name: 리와인더 KI, tag_id: RW_KI, unit: "-"}
```

- `key` — 파일명 정규식의 named group 이름과 같아야 한다
- `short` — `run_id` 생성에 쓴다. 실험1은 `T3_R2_V100`, 실험2는 `KP500_KI300`
- **`tag_id` — 이 인자가 설비의 어느 태그에 해당하는지.** 이 연결 덕분에
  "이번 실험에서 조작한 변수가 어느 요소에 걸려 있는지"를 도면 위에 표시할 수 있다

이 추상화가 없으면 실험 종류가 늘 때마다 `app.py`의 드롭다운을 고쳐야 한다.
모델 추가 때 `app.py`를 안 고치기로 해놓고 데이터 추가 때 고치게 되는 것을 막기 위한 장치다.

캐시는 데이터셋별로 분리한다(열 구성이 다를 수 있으므로).

### 6.2 검증 결과

런 조건은 파일명에 들어 있고 정규식으로 파싱한다 (210/210 성공).

**전수 검증 결과 (210런)**

| 항목 | 결과 |
|---|---|
| 총 레코드 | 268,933행 × 40열 (parquet 5.4 MB, 생성 45초) |
| 조건 격자 | Tension(3~7) × Rewinder(2~7) × Speed(50~200, 25간격) = 210 |
| 런 길이 | 139.9 ~ 142.3 초 |
| 행 수 | 1275 ~ 1300 (중앙값 1281) |
| 샘플링 간격 | 중앙값 0.108 ~ 0.109 s → **9.26 Hz** |
| 미선언 열 | 없음 |
| 열 구조 불일치 | **1개 파일** — `Tension= 3 Rewinder= 2 Speed= 200.xlsx` 에 `Trigger 2` 열 없음 |

40열 = 태그 35개(타임스탬프 제외) + `ts` + `run_id` + factor 3개.

---

## 7. AI 모델 계약 — 이 문서의 핵심

### 7.1 성공 조건

> **모델을 추가할 때 `app.py`를 한 줄도 고치지 않는다.**

이것이 성립하지 않으면 모델 추가는 반복 작업이 아니라 매번 새 공사가 된다.
이를 위해 (1) 진입점과 (2) 출력 형식을 고정한다.

### 7.2 폴더 구조

```
Code/models/<id>/
├─ model.yaml      메타 (입력 태그, 윈도우, 출력 형식, 버전, 바인딩)
├─ predict.py      진입점 함수 1개
└─ artifacts/      가중치 (git 추적 안 함)
```

### 7.3 진입점

```python
def predict(inputs, params) -> dict
```

| 키 | 내용 |
|---|---|
| `inputs["ts"]` | DataFrame. 열 = `model.yaml`의 `inputs.tags` + `ts`(datetime) + `t_s`(경과 초) |
| `inputs["settings"]` | dict. 런 조건 — `{"tension_set": 5, "rewinder_set": 4, "speed_set": 150}` |
| `inputs["extra"]` | dict. `depends_on`에 적은 선행 모델의 출력 |
| `params` | dict. `model.yaml` 기본값 + 대시보드에서 조정한 값 |

반환은 `{"schema": ..., "data": {...}}`.

### 7.4 출력 형식 4종 (고정)

| `schema` | 화면 표현 | 해당 모델 |
|---|---|---|
| `label_segments` | 시계열 위 구간 색칠 | 정상/과도 구간 autolabeling |
| `score_series` | 점수 곡선 + 임계선 | 장력 이상감지 |
| `series` | 생성 시계열(실측과 겹쳐 표시) | 조건 → 장력 신호 생성 |
| `params` | 추천값 표 | Kp/Ki 자동 최적화 |

각 `data` 형식은 `Code/models/_template/predict.py` 하단에 그대로 복사해 쓸 수 있게 적어 두었다.

### 7.5 바인딩은 다대다

```yaml
models:
  - {id: autolabel_ss,    binds: [TS01, TS02, TS03]}   # 한 모델 → 여러 요소
  - {id: tension_anomaly, binds: [TS01], depends_on: [autolabel_ss]}
```
→ `TS01`을 클릭하면 두 모델이 탭으로 나란히 나타난다. 한 요소에 모델 N개가 정상이다.

### 7.6 모델 추가 절차

1. `Code/models/_template/`를 `Code/models/<id>/`로 복사해 채운다
2. `config/models.yaml`의 `models:` 목록에 한 줄 추가
3. 대시보드 재시작

### 7.7 역할 분리

| 역할 | 쓰기 가능 | 읽기만 |
|---|---|---|
| 통합 | `config/`, `Code/app.py`, `Code/tools/`, `shapes/`, `docs/` | `Code/models/` |
| AI 모델러 | `Code/models/<id>/` 내부만 | `config/tags.csv`, 이 문서, 데이터 캐시 |

모델러는 이 문서와 `config/tags.csv`만 보고도 작업할 수 있어야 한다.
그렇지 않다면 이 문서가 부족한 것이다.

---

## 8. 확인 필요 목록

| 항목 | 내용 |
|---|---|
| `TRIGGER_4` 라벨 값 0 / 1 / 2 | 전문가 지정 라벨인 것은 확인됨. **각 값이 무엇을 뜻하는지는 미확인** — 모델 ① 작업에 직접 필요 |
| **`TS02` / `TS03` 번호 배정** | 로드셀 3곳(z 459/663/916)인 것과 `TS01`=z 916 은 확정. **`TS02`/`TS03` 이 z 459/663 중 어느 쪽인지 미확정** — 두 참조도면의 마커 '순서'와 '실측 위치'가 서로 다른 답을 주고, 데이터는 둘 다 `rewinder_set` 상관 1.000 이라 구분 불가. 현재는 '순서'를 채택하고 `ambiguous` 표시. 설비 담당자 확인이 가장 빠름 (§4.4) |
| 전체 삼각형 수 | 3개 서브어셈블리(전체의 38 %) 실측 후 외삽한 600~800만은 추정치. B안 착수 시 재측정 |
| `Feeder speed/accel` | In-feeder인지 Out-feeder인지 열 이름만으로 불명. 현재 In-feeder로 가정 |
| `Master roll speed/accel` | 어느 요소의 마스터롤인지 불명. 현재 설비 레벨로 둠 |
| `Film-Tension Setting Value` | 어느 장력 존의 설정값인지 불명. 현재 설비 레벨로 둠 |
| `*-acceleration/deceleration` | 단위 미상 (시간? 비율?) |
| `OutFeeder-Control` 중복 열 | 동일 이름 2쌍. **값은 동일함을 확인했다** (`OF_TI`=`OF_TI_2`=1200, `OF_HYS`=`OF_HYS_2`=0.005). 왜 2개를 기록하는지는 여전히 불명 |
| 웹가이드(EPC) | STEP 의 `EPC (BST 80Dx350Lx300C)` 를 권출 유닛 x 518 에서 찾아 `EDGE_GUIDER_01` 에 `estimated` 로 연결했다. 2D 도면이 개략도라 좌표 대조가 불가능해 확정하지 못함. 센서 태그도 없어 `enabled: false` |
| `DRY_UNIT` 요소 분할 | 건조부가 STEP 에는 2기(x 2726 / 3629)인데 2D·`line.yaml` 에는 1개 요소다. 현재 둘을 묶어 하나로 두었음. 분리할 필요가 생기면 `element_id` 를 새로 만들어야 함 |
| 실험2(Kp/Ki) 데이터 | **원본 미도착.** `datasets.yaml` 에 자리만 만들어 두었고 `enabled: false`. 폴더 경로와 파일명 규칙 확인 필요 |
| ISO 23247 하위 파트 번호 | 시리즈 구성은 맞으나 파트 번호·발행연도 미검증 |

---

## 9. 참고

- Kritzinger, Karner, Traar, Henjes, Sihn (2018). *Digital Twin in manufacturing: A categorical
  literature review and classification*. IFAC-PapersOnLine 51(11), 1016–1022.
  https://doi.org/10.1016/j.ifacol.2018.08.474
- ISO 23247 — *Automation systems and integration — Digital twin framework for manufacturing*.
  Part 1 개요: https://www.iso.org/standard/75066.html

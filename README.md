# R2R 인쇄설비 디지털트윈 — 형상 · 데이터 · AI 매핑

R2R(Roll-to-Roll) 스크린 프린터 1대를 대상으로, **설비 형상 위에 센서 데이터와 AI 모델을
붙이는 구조**를 만들고 그것을 대시보드로 확인한다.

핵심 아이디어는 하나다 — `element_id` 라는 **단일 공통 키**로 형상 · 태그 · AI 모델 셋을 잇는다.
그래서 모델이나 데이터를 추가할 때 대시보드 코드(`Code/app.py`)를 고치지 않는다.

```
config/line.yaml      element_id 정의 (권위 있는 출처)
        │
        ├─→ shapes/r2r_print_2d.json · r2r_print_3d.json   형상 (클릭 좌표 / 3D 위치)
        ├─→ config/tags.csv                                센서 태그 (1:N, 0개 허용)
        └─→ config/models.yaml                             AI 모델 (N:M)
```

> Kritzinger 등(2018)의 분류 기준으로 현재 단계는 **Digital Shadow** 다 (실측 → 디지털 단방향).
> 최적화 결과가 설비로 되먹여질 때 Digital Twin 이 되며, 그 경계는 의도적으로 넘지 않았다.

---

## 접속

대시보드는 **로컬에서 실행하는 Dash 앱**이다. 공개 호스팅 주소는 없다.
아래 명령으로 띄운 뒤 접속한다.

```bash
python Code/app.py
```

### → http://127.0.0.1:8050

데이터 캐시가 없다면 먼저 한 번 만들어야 한다 (원본 데이터가 있을 때만).

```bash
python Code/tools/build_cache.py      # 원본 xlsx -> parquet 캐시
python Code/tools/build_mesh_3d.py --write   # STEP -> 3D 메시 캐시 (선택)
```

3D 메시 캐시가 없으면 3D 뷰는 바운딩박스 블록으로 자동 대체되며, 나머지 기능은 그대로 동작한다.

---

## 대시보드가 하는 일

| 영역 | 역할 |
|---|---|
| **설비 형상 (2D / 3D 토글)** | 요소를 클릭해 선택한다. **3색 구분** — 실측 센서값 있음(빨강) / 설정값만(주황) / 태그 없음(회색). 파란 링은 이번 실험의 조작 변수. 마우스를 올리면 그 위치의 태그 목록과 **원본 엑셀 열 이름**이 뜬다 |
| **선택 요소 · 센서 태그** | 그 요소의 계측 태그 목록. **출처 배지**로 계측값과 전문가 라벨을 구분한다 |
| **태그 상세** | 이 태그가 원본의 무엇인지 끝까지 추적 — 열 이름 · 파일 경로 · 캐시 열 · 통계 · 현재 런 값 |
| **AI 모델** | 요소에 바인딩된 모델. **0개여도 정상 동작한다** |
| **런 선택 및 계측 데이터** | 실험 조건을 골라 시계열을 본다. 선택 요소의 설정 · 제어 · 소재 값도 같은 형태의 드롭다운으로 함께 고를 수 있다 |
| **데이터 수집 현황** | 원본 열 **전부**를 한 표로. 무엇이 수집되고 무엇이 비어 있는지 보인다 |
| **런 설정 · 소재** | 런 내 상수값. 실험 조작 변수는 파란 테두리 |

### 설계상 지키는 것

- **실측 센서가 없는 요소는 비어 있다고 말한다.** 다른 센서 값으로 대체해 보여주지 않는다.
- **계측(`measured`)과 전문가 라벨(`label`)을 섞지 않는다.** 라벨은 AI 학습의 정답 후보라,
  입력 피처로 넣고 그 라벨을 맞히는 모델을 학습하면 의미가 없어진다.
- **확정되지 않은 것은 확정되지 않았다고 표시한다.** 3D 매핑의 `confidence` 가 그 역할을 한다.
- **선언과 사실을 분리한다.** 사람이 관리하는 것은 매핑 선언(`tags.csv`)이고,
  "이 태그가 시계열인가 상수인가"는 데이터가 결정한다(`column_stats.csv`).

---

## 현재 상태

| 항목 | 내용 |
|---|---|
| 대상 설비 | R2R 스크린 프린터 1대 (`R2R_PRINT_01`) |
| 요소 | 15개 (v1 구현 8개 + 보류 7개) |
| 태그 | 원본 36개 열 **전부** 등록 — 센서 7 / 설정 24 / 내부 5 |
| 데이터 | 실험 1종 · 210런 · 268,933행 (전수 검증 완료) |
| 2D 형상 | 도면 기반 클릭 좌표 |
| 3D 형상 | STEP 어셈블리에서 추출 · 377,939 삼각형 |
| AI 모델 | **0개** (규격과 슬롯만 구현) |

### 3D 형상에 대해

457 MB STEP 어셈블리에서 `TopLoc_Location` 을 누적해 전역좌표를 복원했다
(부모-자식 포함관계 10,501건 전수 검증 / 위반 0건).

`element_id` ↔ 서브어셈블리 매핑은 **부품명 · 구동부 · 참조도면 2종 · 데이터 상관분석**으로
교차검증했다. 예를 들어 In-feeder 는 하모닉드라이브 감속기와 서보모터, 그리고 폭 300 필름
형상(`web 300`)이 함께 들어 있는 서브어셈블리로 특정했다.

확정하지 못한 것은 숨기지 않고 `confidence` 로 구분해 화면에 드러낸다
(장력센서 `TS02`/`TS03` 의 번호 배정, `EDGE_GUIDER_01` 위치).

---

## AI 모델 추가 방법

> **모델을 추가할 때 `app.py` 를 한 줄도 고치지 않는다.** 이것이 이 구조의 성공 조건이다.

1. `Code/models/_template/` 를 `Code/models/<id>/` 로 복사해 채운다
2. `config/models.yaml` 의 `models:` 목록에 한 줄 추가
3. 대시보드 재시작

진입점은 `predict(inputs, params) -> dict` 하나이고, 출력은 4종(`label_segments` ·
`score_series` · `series` · `params`) 중 하나로 고정된다. 자세한 규격은
[`docs/01_schema_spec.md`](docs/01_schema_spec.md) §7 에 있다.

---

## 저장소 구조

```
├─ Code/
│   ├─ app.py                   대시보드 (모델·데이터 추가 시 수정하지 않는다)
│   ├─ tools/                   캐시 생성 · 좌표 추출 · 3D 메시 생성 · 검증
│   └─ models/_template/        AI 모델 규격 템플릿
├─ config/                      line.yaml · tags.csv · datasets.yaml · models.yaml
├─ shapes/                      2D 좌표 · 3D 바운딩박스
├─ docs/01_schema_spec.md       매핑 스키마 및 AI 모델 규격 (상세 문서)
└─ printing_machine_figure/     참조 도면
```

### 저장소에 포함되지 않는 것

원본 자료와 그 파생물은 비공개라 `.gitignore` 로 제외한다.

- `Data/` — 계측 원본 (xlsx)
- `Machine_information_R2R_printing/` — 도면 원본 (**3D STEP 457 MB 포함**)
- `cache/` — parquet 캐시 · 3D 메시 캐시 · 배경 이미지
- `outputs/` — 검증 리포트 · 그림

따라서 이 저장소만 clone 해서는 대시보드를 실행할 수 없다.
원본 데이터를 `Data/` 에 두고 `build_cache.py` 를 먼저 돌려야 한다.

---

## 실행 환경

conda env (Python 3.11) 기준.

| 용도 | 패키지 |
|---|---|
| 대시보드 | `dash` · `plotly` |
| 데이터 | `pandas` · `openpyxl` · `pyarrow` |
| 그림 | `matplotlib` |
| 3D STEP | `cadquery-ocp` (OCP) — **3D 캐시 생성 시에만 필요** |
| 모델 | `torch` · `scikit-learn` · `scipy` |

`app.py` 는 OCP 를 import 하지 않는다. STEP 파싱은 캐시를 만들 때 한 번만 수행하고,
대시보드는 생성된 JSON · npz 만 읽는다.

matplotlib 으로 한글이 든 그림을 그릴 때는 `font.family = "Malgun Gothic"` 을 지정한다
(기본 DejaVu Sans 에는 한글 글리프가 없어 깨진다).

---

## 참고

- Kritzinger, Karner, Traar, Henjes, Sihn (2018). *Digital Twin in manufacturing: A categorical
  literature review and classification*. IFAC-PapersOnLine 51(11), 1016–1022.
  https://doi.org/10.1016/j.ifacol.2018.08.474
- ISO 23247 — *Automation systems and integration — Digital twin framework for manufacturing*.

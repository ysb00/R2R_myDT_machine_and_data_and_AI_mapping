# ============================================================
# R2R 인쇄 설비 디지털트윈 대시보드  (v2)
#
# v1 대비 바뀐 것
#   - 데이터셋 선택기: 실험 종류(조건 인자)가 달라도 UI 가 동적으로 만들어진다
#   - 도면: 센서 실측값 유무에 따라 색 구분 + 글자 확대 + 실험 조작변수 요소 강조
#   - 태그 패널 분리: 센서 실측값 / 런 설정·소재 상수
#   - 태그 클릭 -> 원본 열 이름·경로·통계까지 추적 표시
#   - 데이터 수집 현황 탭: 원본 36개 열이 무엇이고 어떻게 수집되는지 한눈에
#
# 입력 : config/line.yaml, config/tags.csv, config/models.yaml, config/datasets.yaml,
#        shapes/r2r_print_2d.json, cache/<ds>/{runs.parquet, runs_index.csv, column_stats.csv}
# 실행 : python Code/app.py   ->  http://127.0.0.1:8050
# ============================================================
import os, json
import pandas as pd
import yaml
import plotly.graph_objects as go
from PIL import Image
from dash import Dash, dcc, html, Input, Output, State, ALL, ctx, no_update

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *[x.replace("/", os.sep) for x in a])

# ------------------------------------------------------------
# [1] 설정 로드 — 앱 시작 시 1회
# ------------------------------------------------------------
with open(P("config", "line.yaml"), encoding="utf-8") as f:
    LINE = yaml.safe_load(f)
with open(P("config", "models.yaml"), encoding="utf-8") as f:
    MODELS = (yaml.safe_load(f) or {}).get("models") or []
with open(P("config", "datasets.yaml"), encoding="utf-8") as f:
    DATASETS = [d for d in yaml.safe_load(f)["datasets"] if d.get("enabled", True)]
with open(P("shapes", "r2r_print_2d.json"), encoding="utf-8") as f:
    SHAPE = json.load(f)
# 3D 형상(A안 - 바운딩박스 블록). element_id 가 2D 와 같으므로 태그·AI 연결은 그대로 쓰인다.
# 이 파일은 Code/tools/build_shape_3d.py 가 만든다. 대시보드는 읽기만 하며 OCP 를 쓰지 않는다.
with open(P("shapes", "r2r_print_3d.json"), encoding="utf-8") as f:
    SHAPE3D = json.load(f)

TAGS = pd.read_csv(P("config", "tags.csv"), encoding="utf-8")
EQ = LINE["equipments"][0]
ELEM = {e["id"]: e for e in LINE["elements"]}
UNIT = {u["id"]: u["name"] for u in EQ["units"]}
TAGMAP = {t["tag_id"]: t for _, t in TAGS.iterrows()}

# ------------------------------------------------------------
# [2] 데이터셋별 캐시 로드 (런 데이터 + 런 목록 + 열 수집현황)
# ------------------------------------------------------------
DATA = {}
for ds in DATASETS:
    d = ds["cache"]["dir"]
    DATA[ds["id"]] = {
        "ds": ds,
        "runs": pd.read_parquet(P(d, "runs.parquet")),
        "index": pd.read_csv(P(ds["cache"]["index"]), encoding="utf-8-sig"),
        "stats": pd.read_csv(P(d, "column_stats.csv"), encoding="utf-8-sig"),
    }
    # 런당 한 행만 남긴 '런 속성표'. 설정·제어·소재 값은 런 내 상수이므로 첫 행이 곧 그 런의 값이다.
    # 이걸로 "이 설정값이 데이터 전체에서 어떤 값들을 갖는가"를 뽑아 선택 드롭다운을 만든다.
    # 지금은 대부분 값이 하나뿐이지만, 조건을 바꾼 데이터가 쌓이면 그대로 선택지가 된다.
    DATA[ds["id"]]["attrs"] = DATA[ds["id"]]["runs"].drop_duplicates("run_id")
    print(f"[1] {ds['id']}: {DATA[ds['id']]['runs'].shape[0]}행 x "
          f"{DATA[ds['id']]['runs'].shape[1]}열 / 런 {len(DATA[ds['id']]['index'])}개 / "
          f"factors={[x['key'] for x in ds['factors']]}")

# 3D 실제 메시 (B안). 없으면 바운딩박스 블록(A안)으로 자동 대체한다 —
# 메시 캐시는 비공개 STEP 에서 파생되므로 cache/ 에 있고 git 에 없다. 새로 받은 저장소에서는
# Code/tools/build_mesh_3d.py 를 한 번 돌려야 생긴다.
MESH, MESH_META = {}, None
_mp = P("cache", "shapes", "mesh_3d.npz")
if os.path.exists(_mp):
    import numpy as np
    _z = np.load(_mp, allow_pickle=False)
    for k in _z.files:
        if k == "_meta":
            MESH_META = json.loads(str(_z[k][0]))
        elif k.endswith(":v"):
            g = k[:-2]
            MESH[g] = (_z[g + ":v"], _z[g + ":f"])
    print(f"[2a] 3D 메시 {len(MESH)}그룹 / 삼각형 "
          f"{sum(len(f) for _, f in MESH.values()):,} 로드")
else:
    print("[2a] 3D 메시 캐시 없음 -> 바운딩박스 블록으로 표시 "
          "(python Code/tools/build_mesh_3d.py --write 로 생성)")

BG = Image.open(P(SHAPE["background"]["path"]))
W, H = SHAPE["background"]["width"], SHAPE["background"]["height"]
print(f"[2] 요소 {len(ELEM)}개 / 태그 {len(TAGS)}개 / 등록 모델 {len(MODELS)}개")

# ------------------------------------------------------------
# [3] 요소별 상태 판정 — 선언이 아니라 '실제 데이터에 값이 있는가'로 결정
#     3단계: 실측 센서값 있음 / 설정값만 있음 / 태그 없음
# ------------------------------------------------------------
STATE_COLOR = {
    "measured": ("#e8112d", "rgba(232,17,45,0.25)", "실측 센서값 있음"),
    "setting":  ("#f08c00", "rgba(240,140,0,0.18)", "설정값만 있음"),
    "none":     ("#9aa0a6", "rgba(154,160,166,0.12)", "대응 태그 없음"),
}

# 태그의 '출처'를 화면에 명시한다.
#   설비가 측정한 값 / 사람이 넣은 설정값 / 전문가가 직접 지정한 라벨은 성격이 다르다.
#   특히 label 은 AI 학습의 정답(ground truth) 후보이므로 계측값과 섞이면 안 된다.
KIND_KO = {
    "measured":   ("계측",       "#1a7f37"),
    "label":      ("전문가 라벨", "#7b3fb8"),
    "setpoint":   ("설정 목표",   "#b06000"),
    "setting":    ("제어 설정",   "#b06000"),
    "meta":       ("메타",       "#777777"),
    "time":       ("시간축",      "#777777"),
    "unknown":    ("미확인",      "#c0392b"),
    "superseded": ("미사용",      "#999999"),
}

# 3D 매핑을 얼마나 믿을 수 있는가. shapes/r2r_print_3d.json 의 confidence 값과 짝.
#   STEP 도면에서 요소를 찾아낸 근거의 강도가 요소마다 다르므로 화면에 그대로 드러낸다.
CONF_KO = {
    "confirmed": "확정",
    "ambiguous": "번호 배정 미확정 (어느 부품인지는 확실)",
    "estimated": "위치 추정값",
}


def elem_state(eid, dsid):
    # 역할: 요소 하나의 상태를 데이터 기준으로 판정 (도면 색·범례에 사용)
    st = DATA[dsid]["stats"].set_index("tag_id")
    mine = TAGS[TAGS["element_id"] == eid]
    if mine.empty:
        return "none"
    for _, t in mine.iterrows():
        if t["kind"] == "measured" and t["tag_id"] in st.index \
                and bool(st.loc[t["tag_id"], "varying"]):
            return "measured"
    return "setting"


# ------------------------------------------------------------
# [4] 도면 그림 생성
#     dsid 에 따라 '이번 실험의 조작 변수'가 걸린 요소를 추가 강조한다.
# ------------------------------------------------------------
def hover_text(eid, state_label, dsid):
    # 역할: 도면에서 마우스를 올렸을 때 보일 '요소 -> 태그 매핑' 요약을 만든다.
    #       원본 열 이름까지 같이 보여 어떤 계측값이 그 위치에 붙는지 바로 알 수 있게 한다.
    e = ELEM[eid]
    st = DATA[dsid]["stats"].set_index("tag_id")
    lines = [f"<b>{e['name']}</b>",
             f"{eid} · {UNIT.get(e['unit'], e['unit'])} · {state_label}",
             "─────────────────────────"]

    sens = TAGS[(TAGS["element_id"] == eid) & (TAGS["panel"] == "sensor")]
    if len(sens):
        for _, t in sens.head(8).iterrows():
            tid = t["tag_id"]
            mark = "●" if (tid in st.index and bool(st.loc[tid, "varying"])) else "○"
            u = f" [{t['unit']}]" if t["unit"] != "-" else ""
            ko = KIND_KO.get(t["kind"], (t["kind"], ""))[0]
            lines.append(f"{mark} <b>{tid}</b>{u}  <i>{ko}</i>")
            lines.append(f"&nbsp;&nbsp;&nbsp;↳ {t['source_column']}")
    else:
        lines.append("계측 태그 없음")

    setg = TAGS[(TAGS["element_id"] == eid) & (TAGS["panel"] == "setting")]
    if len(setg):
        lines.append(f"<b>설정·소재</b> {len(setg)}개 "
                     f"({', '.join(setg['tag_id'].head(4))}"
                     f"{' …' if len(setg) > 4 else ''})")
    return "<br>".join(lines)


def make_map(dsid, show_empty, sel_eid):
    ds = DATA[dsid]["ds"]
    # 이번 실험에서 조작한 인자가 어느 요소에 걸려 있는가
    knob_elems = {TAGMAP[f["tag_id"]]["element_id"] for f in ds["factors"]
                  if f.get("tag_id") in TAGMAP}

    fig = go.Figure()
    fig.add_layout_image(dict(source=BG, xref="x", yref="y", x=0, y=0,
                              sizex=W, sizey=H, sizing="stretch", layer="below"))

    for state in ("measured", "setting", "none"):
        pts = [h for h in SHAPE["hotspots"]
               if elem_state(h["element_id"], dsid) == state
               and (h["enabled"] or show_empty)]
        if not pts:
            continue
        line, fill, label = STATE_COLOR[state]
        fig.add_trace(go.Scatter(
            x=[h["x"] for h in pts], y=[h["y"] for h in pts],
            mode="markers+text",
            marker=dict(size=[h["r"] * 1.9 for h in pts], color=fill,
                        line=dict(color=line, width=3 if state != "none" else 1.5)),
            text=[ELEM[h["element_id"]]["name"] for h in pts],
            textposition="top center",
            textfont=dict(size=15, color=line, family="Malgun Gothic, sans-serif"),
            # customdata[0] = 클릭 식별용 element_id, [1] = 호버에 띄울 태그 매핑
            customdata=[[h["element_id"], hover_text(h["element_id"], label, dsid)]
                        for h in pts],
            name=label,
            hovertemplate="%{customdata[1]}<extra></extra>",
        ))

    # 이번 실험의 조작 변수가 걸린 요소 — 바깥 링으로 표시
    kn = [h for h in SHAPE["hotspots"] if h["element_id"] in knob_elems]
    if kn:
        fig.add_trace(go.Scatter(
            x=[h["x"] for h in kn], y=[h["y"] for h in kn], mode="markers",
            marker=dict(size=[h["r"] * 3.0 for h in kn], color="rgba(0,0,0,0)",
                        line=dict(color="#1a73e8", width=2.5), symbol="circle"),
            name="이번 실험의 조작 변수", hoverinfo="skip",
        ))

    # 선택된 요소 강조
    sel = [h for h in SHAPE["hotspots"] if h["element_id"] == sel_eid]
    if sel:
        fig.add_trace(go.Scatter(
            x=[h["x"] for h in sel], y=[h["y"] for h in sel], mode="markers",
            marker=dict(size=[h["r"] * 2.6 for h in sel], color="rgba(0,0,0,0)",
                        line=dict(color="#111", width=2), symbol="square"),
            name="선택됨", hoverinfo="skip",
        ))

    fig.update_xaxes(visible=False, range=[0, W], constrain="domain")
    fig.update_yaxes(visible=False, range=[H + 30, -30], scaleanchor="x", scaleratio=1)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), height=470,
                      plot_bgcolor="white", paper_bgcolor="white", clickmode="event",
                      legend=dict(orientation="h", y=-0.02, x=0, font=dict(size=11),
                                  bgcolor="rgba(255,255,255,0.75)"))
    return fig


# ------------------------------------------------------------
# [4-b] 3D 형상 (A안 - 바운딩박스 블록)
#
#   2D 와 같은 element_id / 같은 상태 판정(elem_state) / 같은 호버 텍스트를 쓴다.
#   따라서 여기서 바뀌는 것은 '어떻게 그리는가' 뿐이고, 클릭 이후의 동작
#   (태그 패널 · AI 패널 · 시계열)은 2D 와 완전히 동일하게 재사용된다.
#
#   블록 크기는 STEP 에서 뽑은 실제 바운딩박스 그대로다. 장력센서 롤러는 지름 60 mm 라
#   6.5 m 설비 안에서 아주 작게 보이므로, 클릭·식별은 화면 크기가 고정된 마커가 맡는다.
# ------------------------------------------------------------
# plotly Mesh3d 의 표준 육면체 정점/삼각형 인덱스 (정점 8개, 삼각형 12개)
_CUBE_I = [7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2]
_CUBE_J = [3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3]
_CUBE_K = [0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6]


def box_verts(b):
    # 역할: bbox dict -> Mesh3d 정점 8개. _CUBE_I/J/K 와 짝이 맞는 순서여야 한다.
    x0, x1 = b["x_min"], b["x_max"]
    y0, y1 = b["y_min"], b["y_max"]
    z0, z1 = b["z_min"], b["z_max"]
    return ([x0, x0, x1, x1, x0, x0, x1, x1],
            [y0, y1, y1, y0, y0, y1, y1, y0],
            [z0, z0, z0, z0, z1, z1, z1, z1])


BODY_COLOR = "#b4c0c6"      # 본체 — 참조 렌더처럼 옅은 회녹색으로 깔아 둔다
LIGHTING = dict(ambient=0.58, diffuse=0.82, specular=0.10, roughness=0.62,
                fresnel=0.1)


def add_mesh(fig, key, color, opacity, **kw):
    # 역할: 캐시된 메시 그룹 하나를 Mesh3d 로 올린다. 없으면 조용히 건너뛴다.
    m = MESH.get(key)
    if m is None:
        return False
    v, f = m
    fig.add_trace(go.Mesh3d(
        x=v[:, 0], y=v[:, 1], z=v[:, 2], i=f[:, 0], j=f[:, 1], k=f[:, 2],
        color=color, opacity=opacity, flatshading=True,
        lighting=LIGHTING, showlegend=False, **kw))
    return True


def make_map3d(dsid, show_empty, sel_eid):
    """3D 뷰. 메시 캐시가 있으면 실제 형상, 없으면 바운딩박스 블록으로 그린다.

    표현 방식은 참조 렌더(digital twin machine component mapping)를 따른다 —
    설비 본체는 옅게 깔고, 매핑된 요소만 상태색으로 강조한 뒤 지시선 라벨을 붙인다.
    어느 쪽이든 element_id 가 같으므로 클릭 이후 동작은 2D 와 완전히 동일하다.

    반환: (figure, curve_eids)  curve_eids[curveNumber] = element_id 또는 None.
          Mesh3d 는 정점마다 customdata 를 달아야 해서(수만 개) 낭비가 크므로,
          클릭 식별은 트레이스 번호 → element_id 매핑으로 처리한다.
    """
    ds = DATA[dsid]["ds"]
    knob_elems = {TAGMAP[f["tag_id"]]["element_id"] for f in ds["factors"]
                  if f.get("tag_id") in TAGMAP}
    use_mesh = bool(MESH)
    fig = go.Figure()
    curve_eids = []

    def owner(eid=None):
        # 역할: 방금 추가된 트레이스가 어느 요소의 것인지 기록 (클릭 식별용)
        while len(curve_eids) < len(fig.data):
            curve_eids.append(eid)

    # 어떤 요소를 '요소로서' 강조할지 먼저 정한다.
    shown = {e["element_id"] for e in SHAPE3D["elements"]
             if e["element_id"] in ELEM and (e["enabled"] or show_empty)}

    # --- 설비 본체 ---------------------------------------------------
    if use_mesh:
        for key in MESH:
            if key.startswith("U:"):
                add_mesh(fig, key, BODY_COLOR, 0.38, hoverinfo="skip")
                owner()
        # 강조하지 않는 요소도 본체로는 그려야 설비에 구멍이 나지 않는다
        for e in SHAPE3D["elements"]:
            if e["element_id"] not in shown:
                add_mesh(fig, f"E:{e['element_id']}", BODY_COLOR, 0.38, hoverinfo="skip")
                owner()
    else:
        for c in SHAPE3D["context"]:
            vx, vy, vz = box_verts(c["bbox"])
            fig.add_trace(go.Mesh3d(x=vx, y=vy, z=vz, i=_CUBE_I, j=_CUBE_J, k=_CUBE_K,
                                    color="#c8ccd2", opacity=0.10, flatshading=True,
                                    hoverinfo="skip", showlegend=False, name=c["name"]))
            owner()

    # --- 매핑된 요소 — 2D 와 같은 3색 상태 구분 ------------------------
    # 권취부에 요소 5개가 80cm 안에 몰려 있어 라벨이 겹친다. 높이순 계단식으로 띄운다.
    live = [e for e in SHAPE3D["elements"] if e["element_id"] in shown]
    tier = {e["element_id"]: i for i, e in
            enumerate(sorted(live, key=lambda e: -e["center"][2]))}
    ztop = SHAPE3D["extent"]["z_max"]

    legend_done = set()
    for e in live:
        eid = e["element_id"]
        state = elem_state(eid, dsid)
        line, fill, label = STATE_COLOR[state]
        conf = e.get("confidence", "confirmed")
        ht = hover_text(eid, label, dsid)
        if conf != "confirmed":
            ht += f"<br><i>※ 3D 매핑 {CONF_KO[conf]}</i>"

        if use_mesh and f"E:{eid}" in MESH:
            add_mesh(fig, f"E:{eid}", line, 0.98,
                     hovertemplate=f"{ht}<extra></extra>")
            owner(eid)
        else:
            vx, vy, vz = box_verts(e["bbox"])
            fig.add_trace(go.Mesh3d(x=vx, y=vy, z=vz, i=_CUBE_I, j=_CUBE_J, k=_CUBE_K,
                                    color=line, opacity=0.6, flatshading=True,
                                    showlegend=False,
                                    hovertemplate=f"{ht}<extra></extra>"))
            owner(eid)

        # 지시선 + 라벨 — 참조 렌더의 표기 방식
        cx, cy, _ = e["center"]
        ztag = ztop + 180 + 260 * (tier[eid] % 3)
        fig.add_trace(go.Scatter3d(
            x=[cx, cx], y=[cy, cy], z=[e["bbox"]["z_max"], ztag],
            mode="lines", line=dict(color=line, width=2),
            hoverinfo="skip", showlegend=False))
        owner(eid)
        fig.add_trace(go.Scatter3d(
            x=[cx], y=[cy], z=[ztag], mode="markers+text",
            marker=dict(size=7, color=fill, line=dict(color=line, width=2),
                        symbol="circle" if conf == "confirmed" else "diamond"),
            text=[f" {ELEM[eid]['name']} "], textposition="top center",
            textfont=dict(size=12, color=line, family="Malgun Gothic, sans-serif"),
            hovertemplate=f"{ht}<extra></extra>",
            legendgroup=state, name=label,
            showlegend=state not in legend_done))
        owner(eid)
        legend_done.add(state)

    # 이번 실험의 조작 변수가 걸린 요소
    kn = [e for e in live if e["element_id"] in knob_elems]
    if kn:
        fig.add_trace(go.Scatter3d(
            x=[e["center"][0] for e in kn], y=[e["center"][1] for e in kn],
            z=[ztop + 180 + 260 * (tier[e["element_id"]] % 3) for e in kn],
            mode="markers",
            marker=dict(size=17, color="rgba(26,115,232,0.14)",
                        line=dict(color="#1a73e8", width=2)),
            name="이번 실험의 조작 변수", hoverinfo="skip"))
        owner()

    # 선택된 요소 — 바운딩박스 모서리를 덧그려 강조
    sel = [e for e in SHAPE3D["elements"] if e["element_id"] == sel_eid]
    if sel:
        vx, vy, vz = box_verts(sel[0]["bbox"])
        ed = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6),
              (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
        ex, ey, ez = [], [], []
        for a, bb in ed:
            ex += [vx[a], vx[bb], None]
            ey += [vy[a], vy[bb], None]
            ez += [vz[a], vz[bb], None]
        fig.add_trace(go.Scatter3d(x=ex, y=ey, z=ez, mode="lines",
                                   line=dict(color="#111", width=4),
                                   name="선택됨", hoverinfo="skip"))
        owner(sel_eid)

    ext = SHAPE3D["extent"]
    fig.update_layout(
        height=470, margin=dict(l=0, r=0, t=0, b=0),
        paper_bgcolor="white", clickmode="event",
        legend=dict(orientation="h", y=0.02, x=0, font=dict(size=11),
                    bgcolor="rgba(255,255,255,0.75)"),
        scene=dict(
            # aspectmode="data" 라야 6.5 m x 1.8 m x 1.9 m 비율이 실제대로 보인다
            aspectmode="data",
            xaxis=dict(title="웹 진행방향 X (mm)", range=[ext["x_min"], ext["x_max"]],
                       backgroundcolor="#fafbfc", gridcolor="#e6e8eb"),
            yaxis=dict(title="폭 Y (mm)", range=[ext["y_min"], ext["y_max"]],
                       backgroundcolor="#fafbfc", gridcolor="#e6e8eb"),
            # 라벨을 설비 위로 띄우므로 z 범위를 그만큼 넓힌다
            zaxis=dict(title="높이 Z (mm)", range=[ext["z_min"], ext["z_max"] + 1000],
                       backgroundcolor="#fafbfc", gridcolor="#e6e8eb"),
            camera=dict(eye=dict(x=-1.1, y=-1.9, z=0.75),
                        up=dict(x=0, y=0, z=1)),
        ))
    return fig, curve_eids


# ------------------------------------------------------------
# [5] 레이아웃
# ------------------------------------------------------------
CARD = {"border": "1px solid #dcdfe4", "borderRadius": "8px", "padding": "12px 14px",
        "background": "#fff", "marginBottom": "10px"}
H3 = {"margin": "0 0 8px 0", "fontSize": "14px", "color": "#333",
      "borderLeft": "4px solid #e8112d", "paddingLeft": "8px", "fontWeight": "700"}
TH = {"textAlign": "left", "padding": "4px 6px", "borderBottom": "1px solid #ddd",
      "color": "#666", "fontWeight": "600"}

app = Dash(__name__, title="R2R 인쇄설비 디지털트윈", suppress_callback_exceptions=True)
app.layout = html.Div(style={"fontFamily": "Malgun Gothic, sans-serif",
                             "background": "#f4f5f7", "padding": "14px"}, children=[

    html.Div(style={"display": "flex", "alignItems": "center", "gap": "14px",
                    "marginBottom": "10px", "flexWrap": "wrap"}, children=[
        html.H2(f"{EQ['name']} 디지털트윈", style={"margin": 0, "fontSize": "20px"}),
        html.Span("데이터셋", style={"fontSize": "12px", "color": "#666"}),
        dcc.Dropdown(id="ds", clearable=False, style={"width": "330px"},
                     options=[{"label": d["name"], "value": d["id"]} for d in DATASETS],
                     value=DATASETS[0]["id"]),
        dcc.Checklist(id="show-empty", options=[{"label": " 태그 없는 요소도 표시",
                                                 "value": "y"}], value=[],
                      style={"fontSize": "12px"}),
    ]),

    html.Div(style={"display": "flex", "gap": "10px", "alignItems": "flex-start"}, children=[
        html.Div(style={"flex": "3", "minWidth": "640px", **CARD}, children=[
            html.Div(style={"display": "flex", "alignItems": "center",
                            "justifyContent": "space-between", "marginBottom": "8px"}, children=[
                html.H3("설비 형상", style={**H3, "margin": 0}),
                # 2D / 3D 는 같은 element_id 를 쓰므로 전환해도 선택 상태가 유지된다
                dcc.RadioItems(id="view", value="2d", inline=True,
                               options=[{"label": " 2D 도면", "value": "2d"},
                                        {"label": " 3D 블록", "value": "3d"}],
                               style={"fontSize": "12px"},
                               inputStyle={"marginRight": "3px", "marginLeft": "10px"}),
            ]),
            dcc.Graph(id="map", config={"displayModeBar": False}),
            html.Div(id="view-note", style={"fontSize": "11px", "color": "#999",
                                            "marginTop": "4px"}),
        ]),
        html.Div(style={"flex": "2", "minWidth": "380px"}, children=[
            html.Div(style=CARD, children=[html.H3("선택 요소 · 센서 태그", style=H3),
                                           html.Div(id="elem-info")]),
            html.Div(style=CARD, children=[html.H3("태그 상세 (매핑 추적)", style=H3),
                                           html.Div(id="tag-detail")]),
            html.Div(style=CARD, children=[html.H3("AI 모델", style=H3),
                                           html.Div(id="ai-panel")]),
        ]),
    ]),

    html.Div(style=CARD, children=[
        html.H3("런 선택 및 계측 데이터", style=H3),
        html.Div(id="run-picker", style={"display": "flex", "gap": "10px",
                                         "alignItems": "center", "flexWrap": "wrap",
                                         "marginBottom": "8px"}),
        # 선택한 요소의 설정·제어·소재 상수값. 런마다 고정이라 그래프에는 못 올리지만
        # 그 요소를 볼 때 같이 봐야 의미가 있어 런 선택 바로 아래에 접이식으로 둔다.
        html.Div(id="run-settings", style={"marginBottom": "8px"}),
        html.Div(id="run-note", style={"fontSize": "12px", "color": "#666",
                                       "marginBottom": "4px"}),
        dcc.Graph(id="ts", config={"displayModeBar": False}),
    ]),

    html.Div(style=CARD, children=[
        dcc.Tabs(id="tabs", value="collect", children=[
            dcc.Tab(label="데이터 수집 현황", value="collect",
                    children=[html.Div(id="collect-tab", style={"padding": "10px 2px"})]),
            dcc.Tab(label="런 설정 · 소재 (상수값)", value="setting",
                    children=[html.Div(id="setting-tab", style={"padding": "10px 2px"})]),
        ]),
    ]),

    dcc.Store(id="sel-elem", data=None),
    dcc.Store(id="sel-tag", data=None),
    # 3D 트레이스 번호 -> element_id. 메시에 정점별 customdata 를 다는 낭비를 피한다.
    dcc.Store(id="map-curves", data=[]),
])


# ------------------------------------------------------------
# [6] 런 선택 UI — factors 개수만큼 드롭다운을 동적으로 만든다
#     실험 종류가 달라도 이 코드는 바뀌지 않는다.
# ------------------------------------------------------------
@app.callback(Output("run-picker", "children"), Input("ds", "value"))
def build_picker(dsid):
    idx, ds = DATA[dsid]["index"], DATA[dsid]["ds"]
    out = []
    for f in ds["factors"]:
        vals = sorted(idx[f["key"]].unique())
        out += [html.Span(f"{f['name']} ({f['unit']})",
                          style={"fontSize": "12px", "color": "#444"}),
                dcc.Dropdown(id={"type": "factor", "key": f["key"]}, clearable=False,
                             options=[{"label": str(v), "value": int(v)} for v in vals],
                             value=int(vals[0]), style={"width": "110px"})]
    return out


# ------------------------------------------------------------
# [7] 도면 + 클릭 처리
# ------------------------------------------------------------
@app.callback(Output("map", "figure"), Output("view-note", "children"),
              Output("map-curves", "data"),
              Input("ds", "value"), Input("show-empty", "value"), Input("sel-elem", "data"),
              Input("view", "value"))
def draw_map(dsid, show_empty, sel_eid, view):
    se = "y" in (show_empty or [])
    if view == "3d":
        unsure = [e["element_id"] for e in SHAPE3D["elements"]
                  if e.get("confidence", "confirmed") != "confirmed" and (e["enabled"] or se)]
        if MESH:
            note = (f"STEP 원본 형상 (삼각형 {MESH_META['tri']:,}개 · 부품 "
                    f"{MESH_META['part_kept']:,}/{MESH_META['part_total']:,}). "
                    "드래그로 회전 · 휠로 확대. 설비 본체는 옅게, 매핑된 요소만 상태색으로 "
                    "강조했습니다. 요소나 라벨을 클릭하면 2D 와 똑같이 패널이 연동됩니다.")
        else:
            note = ("메시 캐시가 없어 바운딩박스 블록으로 표시 중입니다 "
                    "(python Code/tools/build_mesh_3d.py --write 로 생성).")
        if unsure:
            note += (f"  ◆ 마름모 라벨({', '.join(unsure)})은 매핑이 확정되지 않았습니다 "
                     f"— 마우스를 올리면 사유가 표시됩니다.")
        fig, curves = make_map3d(dsid, se, sel_eid)
        return fig, note, curves
    return make_map(dsid, se, sel_eid), "", []


@app.callback(Output("sel-elem", "data"), Output("sel-tag", "data"),
              Input("map", "clickData"), Input({"type": "tagrow", "tag": ALL}, "n_clicks"),
              State("sel-elem", "data"), State("map-curves", "data"),
              prevent_initial_call=True)
def on_click(click, _n, cur, curves):
    # 도면 클릭 -> 요소 선택(태그 선택 해제) / 태그 행 클릭 -> 태그 선택
    trig = ctx.triggered_id
    if trig == "map":
        if not click:
            return no_update, no_update
        pt = click["points"][0]
        cd = pt.get("customdata")       # 2D 는 점마다 customdata 를 달아 둔다
        if cd:
            return (cd[0] if isinstance(cd, (list, tuple)) else cd), None
        # 3D 메시는 정점이 수만 개라 customdata 를 달지 않고 트레이스 번호로 찾는다.
        # curveNumber 가 없거나 범위를 벗어나면 음수 인덱싱으로 엉뚱한 요소가 잡히므로
        # 범위를 명시적으로 확인한다.
        cn = pt.get("curveNumber")
        eid = curves[cn] if (curves and isinstance(cn, int)
                             and 0 <= cn < len(curves)) else None
        if not eid:                     # 본체·강조용 트레이스에는 소유 요소가 없다
            return no_update, no_update
        return eid, None
    if isinstance(trig, dict) and trig.get("type") == "tagrow":
        if not any(n for n in (_n or []) if n):
            return no_update, no_update
        return cur, trig["tag"]
    return no_update, no_update


# ------------------------------------------------------------
# [8] 선택 요소의 '센서 실측값' 태그 목록 (클릭 가능)
#     상수(설정·소재)는 여기 두지 않고 아래 탭으로 보낸다.
# ------------------------------------------------------------
def match_runs(dsid, sids, svals):
    # 역할: 설정 드롭다운으로 고른 조건을 모두 만족하는 런 목록.
    #       지금은 값이 하나뿐이라 전체 런이 나오지만, 조건이 늘면 그대로 필터가 된다.
    a = DATA[dsid]["attrs"]
    for sid, sv in zip(sids or [], svals or []):
        tid = sid["tag"]
        if sv is None or tid not in a.columns:
            continue
        a = a[a[tid].astype(str) == str(sv)]
    return a["run_id"].tolist()


def setting_options(dsid, tid):
    # 역할: 이 설정 태그가 데이터 전체에서 실제로 가진 값 목록.
    #       지금은 대부분 1개뿐이라 선택지가 하나인 드롭다운이 되지만,
    #       조건을 바꾼 런이 쌓이면 코드를 고치지 않아도 그대로 선택지가 늘어난다.
    a = DATA[dsid]["attrs"]
    if tid not in a.columns:
        return []
    vals = a[tid].dropna().unique().tolist()
    try:
        vals = sorted(vals)
    except TypeError:
        vals = sorted(vals, key=str)
    return vals


@app.callback(Output("run-settings", "children"),
              Input("sel-elem", "data"), Input("ds", "value"))
def setting_box(eid, dsid):
    # 역할: 선택한 요소의 '설정·제어·소재' 값을 런 선택 드롭다운과 똑같은 형태의
    #       선택 컨트롤로 만든다. 값이 하나뿐이면 선택지도 하나지만, 형태는 동일하다.
    #       특정 요소를 하드코딩하지 않는다 — panel=setting 태그가 있으면 전부 동작한다.
    key = eid or EQ["id"]
    label = ELEM[key]["name"] if key in ELEM else EQ["name"] + " (요소 미선택)"
    mine = TAGS[(TAGS["element_id"] == key) & (TAGS["panel"] == "setting")]
    if mine.empty:
        return html.Div(f"{label} — 이 요소에는 설정 · 제어 값이 없습니다.",
                        style={"fontSize": "11.5px", "color": "#aaa"})
    knob = {f["tag_id"] for f in DATA[dsid]["ds"]["factors"] if f.get("tag_id")}

    ctrls = []
    for _, t in mine.iterrows():
        tid = t["tag_id"]
        vals = setting_options(dsid, tid)
        ko, kc = KIND_KO.get(t["kind"], (t["kind"], "#777"))
        isknob = tid in knob
        ctrls.append(html.Div(style={"marginRight": "4px"}, children=[
            html.Div([f"{t['name_ko']}",
                      html.Span(f" ({t['unit']})" if t["unit"] != "-" else "",
                                style={"color": "#999"}),
                      html.Span(f" · {ko}", style={"color": kc, "fontWeight": "700"})],
                     style={"fontSize": "11px", "color": "#444", "marginBottom": "2px"}),
            dcc.Dropdown(id={"type": "setting", "tag": tid}, clearable=False,
                         options=[{"label": str(v), "value": str(v)} for v in vals],
                         value=str(vals[0]) if vals else None,
                         # 선택지가 하나여도 비활성화하지 않는다 — 런 선택 드롭다운과
                         # 형태를 똑같이 두어야 '나중에 늘어날 자리'임이 드러난다.
                         style={"width": "150px",
                                "border": "1px solid #1a73e8" if isknob else None}),
            html.Div(tid + (f" · 값 {len(vals)}종" if len(vals) > 1 else " · 현재 단일값"),
                     style={"fontSize": "9.5px",
                            "color": "#1a73e8" if len(vals) > 1 else "#bbb"}),
        ]))

    n_multi = sum(1 for _, t in mine.iterrows()
                  if len(setting_options(dsid, t["tag_id"])) > 1)
    return html.Div([
        html.Div([
            html.B(f"{label} 의 설정 · 제어 · 소재"),
            html.Span(f"  — {len(ctrls)}개 중 {n_multi}개가 런마다 다름. "
                      f"나머지는 현재 데이터에서 값이 하나뿐이라 선택지가 하나입니다 "
                      f"(조건을 바꾼 런이 쌓이면 자동으로 늘어납니다).",
                      style={"color": "#888", "fontWeight": "400"})],
            style={"fontSize": "12px", "color": "#444", "marginBottom": "6px"}),
        html.Div(ctrls, style={"display": "flex", "gap": "10px", "flexWrap": "wrap",
                               "alignItems": "flex-start"}),
    ], style={"border": "1px solid #dcdfe4", "borderRadius": "6px",
              "padding": "8px 10px", "background": "#fbfcfd"})


@app.callback(Output("elem-info", "children"),
              Input("sel-elem", "data"), Input("ds", "value"), Input("sel-tag", "data"))
def show_elem(eid, dsid, seltag):
    key = eid or EQ["id"]
    st = DATA[dsid]["stats"].set_index("tag_id")
    if eid:
        e = ELEM[eid]
        sub = f"{eid} · {UNIT.get(e['unit'], e['unit'])} · {e['role']}"
        title = e["name"]
    else:
        title, sub = EQ["name"], f"{EQ['id']} · 설비 레벨 (요소 미선택)"
    head = [html.Div(title, style={"fontSize": "18px", "fontWeight": "700"}),
            html.Div(sub, style={"fontSize": "12px", "color": "#777", "marginBottom": "8px"})]

    mine = TAGS[(TAGS["element_id"] == key) & (TAGS["panel"] == "sensor")]
    n_set = len(TAGS[(TAGS["element_id"] == key) & (TAGS["panel"] == "setting")])
    if mine.empty:
        return head + [
            html.Div("이 요소에는 실측 센서 태그가 없습니다.",
                     style={"color": "#b06000", "fontSize": "13px"}),
            html.Div(f"설정값 태그 {n_set}개는 아래 '런 선택 및 계측 데이터'의 "
                     f"접이식 목록에서 볼 수 있습니다.",
                     style={"color": "#999", "fontSize": "11px", "marginTop": "4px"})]

    rows = [html.Tr([html.Th(c, style=TH) for c in ["태그", "출처", "단위", "주기", ""]])]
    for _, t in mine.iterrows():
        tid = t["tag_id"]
        ok = tid in st.index and bool(st.loc[tid, "varying"])
        miss = int(st.loc[tid, "missing_runs"]) if tid in st.index else 0
        on = (tid == seltag)
        ko, kc = KIND_KO.get(t["kind"], (t["kind"], "#777"))
        rows.append(html.Tr(id={"type": "tagrow", "tag": tid}, n_clicks=0, children=[
            html.Td(html.Div([
                html.Div(tid, style={"fontWeight": "700", "fontSize": "12.5px"}),
                html.Div(t["name_ko"], style={"fontSize": "11px", "color": "#888"})]),
                style={"padding": "5px 6px"}),
            html.Td(html.Span(ko, style={
                "fontSize": "10.5px", "fontWeight": "700", "color": kc,
                "border": f"1px solid {kc}", "borderRadius": "9px",
                "padding": "1px 7px", "whiteSpace": "nowrap"}),
                style={"padding": "5px 6px"}),
            html.Td(t["unit"], style={"padding": "5px 6px"}),
            html.Td(f"{t['sample_hz']:g} Hz" if pd.notna(t["sample_hz"]) else "-",
                    style={"padding": "5px 6px", "fontSize": "11.5px"}),
            html.Td(("결측 %d런" % miss) if miss else ("◀" if on else ("" if ok else "상수")),
                    style={"padding": "5px 6px", "fontSize": "11px", "color": "#c00"}),
        ], style={"cursor": "pointer", "borderBottom": "1px solid #f0f0f0",
                  "background": "#fff6f6" if on else "transparent"}))
    return head + [
        html.Table(rows, style={"width": "100%", "fontSize": "12px",
                                "borderCollapse": "collapse"}),
        html.Div("태그 행을 클릭하면 원본 열 매핑과 통계를 볼 수 있습니다.",
                 style={"fontSize": "11px", "color": "#999", "marginTop": "6px"})]


# ------------------------------------------------------------
# [9] 태그 상세 — "이 태그가 원본의 무엇인가"를 끝까지 추적해 보여준다
# ------------------------------------------------------------
@app.callback(Output("tag-detail", "children"),
              Input("sel-tag", "data"), Input("ds", "value"),
              Input({"type": "factor", "key": ALL}, "value"),
              State({"type": "factor", "key": ALL}, "id"))
def show_tag(tid, dsid, fvals, fids):
    if not tid:
        return html.Div("태그를 클릭하면 원본 열 이름 · 파일 경로 · 통계가 표시됩니다.",
                        style={"color": "#999", "fontSize": "13px"})
    t, ds = TAGMAP[tid], DATA[dsid]["ds"]
    st = DATA[dsid]["stats"].set_index("tag_id")
    s = st.loc[tid] if tid in st.index else None

    run_id = "_".join(f"{f['short']}{v}" for f, v in zip(ds["factors"], fvals or [])) \
        if fvals and len(fvals) == len(ds["factors"]) else None
    cur = ""
    if run_id:
        d = DATA[dsid]["runs"]
        d = d[d["run_id"] == run_id]
        if not d.empty and tid in d.columns:
            v = pd.to_numeric(d[tid], errors="coerce")
            cur = (f"{len(d)}점 · 평균 {v.mean():.4g} · 범위 {v.min():.4g} ~ {v.max():.4g}"
                   if v.notna().any() else f"{len(d)}점 · {d[tid].iloc[0]}")

    def row(k, v):
        return html.Tr([html.Td(k, style={"padding": "3px 8px 3px 0", "color": "#777",
                                          "whiteSpace": "nowrap", "verticalAlign": "top"}),
                        html.Td(v, style={"padding": "3px 0", "fontFamily": "Consolas, monospace",
                                          "wordBreak": "break-all"})])

    body = [
        row("원본 열 이름", html.B(str(t["source_column"]))),
        row("데이터셋", f"{ds['id']}"),
        row("원본 경로", f"{ds['source']['root']}/{ds['source']['glob']}"),
        row("캐시 열", f"{ds['cache']['dir']}/runs.parquet → {tid}"),
        row("요소", str(t["element_id"])),
        row("출처", html.Span(KIND_KO.get(t["kind"], (t["kind"], "#777"))[0]
                            + ("  ← 설비 계측값이 아니라 사람이 지정한 값"
                               if t["kind"] == "label" else ""),
                            style={"fontWeight": "700",
                                   "color": KIND_KO.get(t["kind"], ("", "#777"))[1]})),
        row("단위 / 주기", f"{t['unit']} / "
                        f"{t['sample_hz'] if pd.notna(t['sample_hz']) else '-'} Hz"),
    ]
    if s is not None:
        body += [row("전체 통계", f"min {s['min']} · max {s['max']} · mean {s['mean']}"),
                 row("수집 현황", f"변동런 {s['varying_runs']} / 상수런 {s['const_runs']} / "
                                f"결측런 {s['missing_runs']}")]
    if cur:
        body += [row("현재 런", f"{run_id} · {cur}")]
    if isinstance(t["note"], str) and t["note"].strip():
        body += [row("비고", html.Span(t["note"], style={"color": "#b06000"}))]

    return [html.Div(tid, style={"fontSize": "15px", "fontWeight": "700",
                                 "marginBottom": "6px"}),
            html.Table(body, style={"fontSize": "11.5px", "borderCollapse": "collapse"})]


# ------------------------------------------------------------
# [10] AI 패널 — models.yaml 만 읽는다. 모델 0개여도 정상 동작.
# ------------------------------------------------------------
@app.callback(Output("ai-panel", "children"), Input("sel-elem", "data"))
def show_ai(eid):
    if not eid:
        return html.Div("요소를 선택하면 등록된 AI 모델이 표시됩니다.",
                        style={"color": "#999", "fontSize": "13px"})
    bound = [m for m in MODELS if m.get("enabled", True) and eid in (m.get("binds") or [])]
    if not bound:
        return html.Div([
            html.Div("등록된 모델 없음", style={"color": "#999", "fontSize": "13px"}),
            html.Div(f"Code/models/<id>/ 를 규격대로 만들고 config/models.yaml 의 "
                     f"binds 에 '{eid}' 를 추가하면 여기에 나타납니다.",
                     style={"color": "#bbb", "fontSize": "11px", "marginTop": "6px"})])
    return dcc.Tabs([dcc.Tab(label=m.get("name", m["id"]), children=[
        html.Div(style={"padding": "10px 4px"}, children=[
            html.Div(f"{m['id']}  v{m.get('version', '?')}",
                     style={"fontSize": "12px", "color": "#777"}),
            html.Div(f"선행 모델: {', '.join(m.get('depends_on', [])) or '없음'}",
                     style={"fontSize": "12px", "color": "#777"})])]) for m in bound])


# ------------------------------------------------------------
# [11] 시계열 — 태그가 선택돼 있으면 그 태그만, 아니면 요소의 센서 태그 전부
# ------------------------------------------------------------
@app.callback(Output("ts", "figure"), Output("run-note", "children"),
              Input("ds", "value"), Input({"type": "factor", "key": ALL}, "value"),
              Input("sel-elem", "data"), Input("sel-tag", "data"),
              Input({"type": "setting", "tag": ALL}, "value"),
              State({"type": "factor", "key": ALL}, "id"),
              State({"type": "setting", "tag": ALL}, "id"))
def show_ts(dsid, fvals, eid, seltag, svals, fids, sids):
    ds = DATA[dsid]["ds"]
    if not fvals or len(fvals) != len(ds["factors"]):
        return go.Figure(layout=dict(height=300)), "런 선택 준비 중"
    run_id = "_".join(f"{f['short']}{v}" for f, v in zip(ds["factors"], fvals))
    d = DATA[dsid]["runs"]
    d = d[d["run_id"] == run_id]
    if d.empty:
        return (go.Figure(layout=dict(height=300, annotations=[
            dict(text=f"{run_id} 런 없음", showarrow=False)])), f"{run_id} · 데이터 없음")

    st = DATA[dsid]["stats"].set_index("tag_id")
    if seltag:
        cols, src = [seltag], f"태그 {seltag}"
    else:
        key = eid or EQ["id"]
        cols = [t for t in TAGS[(TAGS["element_id"] == key) &
                                (TAGS["panel"] == "sensor")]["tag_id"]
                if t in d.columns and t in st.index and bool(st.loc[t, "varying"])]
        src = f"{key} 의 센서 태그 {len(cols)}개"
    # 실측 센서가 없는 요소(Unwinder, In-feeder, Out-feeder 등)는 '비어 있음'을 그대로 보인다.
    # 예전에는 장력 3채널로 대체했는데, 그 요소의 계측값처럼 오해되기 쉬웠다.
    # 디지털트윈 문서로서 '센서가 없다'는 사실 자체가 전달되어야 할 정보다.
    if not cols:
        n_set = len(TAGS[(TAGS["element_id"] == (eid or EQ["id"])) &
                         (TAGS["panel"] == "setting")])
        name = ELEM[eid]["name"] if eid in ELEM else EQ["name"]
        msg = (f"{name} 에는 실측 센서가 없습니다<br>"
               f"<span style='font-size:12px'>이 요소에 걸린 값은 "
               f"설정·제어 상수 {n_set}개뿐입니다 — 위 접이식 목록에서 확인하세요.</span>")
        return (go.Figure(layout=dict(
            height=300, plot_bgcolor="#fafbfc",
            xaxis=dict(visible=False), yaxis=dict(visible=False),
            annotations=[dict(text=msg, showarrow=False, font=dict(size=15, color="#b06000"),
                              xref="paper", yref="paper", x=0.5, y=0.5)])),
            f"{run_id} · {name} — 실측 센서 태그 없음 (장력 채널로 대체하지 않습니다)")

    sec = (d["ts"] - d["ts"].iloc[0]).dt.total_seconds()
    fig = go.Figure()
    for c in cols:
        t = TAGMAP.get(c)
        u = t["unit"] if t is not None else ""
        ko = t["name_ko"] if t is not None else c
        fig.add_trace(go.Scatter(x=sec, y=pd.to_numeric(d[c], errors="coerce"),
                                 mode="lines", name=f"{ko} · {c} [{u}]",
                                 line=dict(width=1.3)))
    fig.update_layout(height=300, margin=dict(l=55, r=10, t=10, b=38),
                      xaxis_title="경과 시간 (s)", plot_bgcolor="#fafbfc",
                      # 계측값이 1개일 때도 무엇을 그린 건지 보이도록 범례를 항상 켠다
                      showlegend=True,
                      legend=dict(orientation="h", y=1.14, x=0, font=dict(size=11)))
    cond = " · ".join(f"{f['name']}={v}{f['unit']}" for f, v in zip(ds["factors"], fvals))
    note = f"{run_id}  ({cond})  ·  {len(d)}점 / {sec.iloc[-1]:.0f}초  ·  {src}"

    # 설정 드롭다운으로 고른 조건이 지금 보고 있는 런과 맞는지 확인한다.
    # 값이 하나뿐인 지금은 항상 일치하지만, 조건을 바꾼 런이 쌓이면 여기가 실제 필터가 된다.
    bad = []
    for sid, sv in zip(sids or [], svals or []):
        tid = sid["tag"]
        if sv is None or tid not in d.columns:
            continue
        if str(d[tid].iloc[0]) != str(sv):
            bad.append(f"{tid} 선택 {sv} ≠ 이 런 {d[tid].iloc[0]}")
    if bad:
        n_ok = len(match_runs(dsid, sids, svals))
        note += ("  ⚠ 설정 선택과 불일치: " + " / ".join(bad)
                 + f"  (조건에 맞는 런 {n_ok}개 — 위 런 선택을 바꾸세요)")
    return fig, note


# ------------------------------------------------------------
# [12] 데이터 수집 현황 탭 — 원본 열 전부를 한 표로
# ------------------------------------------------------------
@app.callback(Output("collect-tab", "children"), Input("ds", "value"))
def show_collect(dsid):
    st = DATA[dsid]["stats"].set_index("tag_id")
    idx, ds = DATA[dsid]["index"], DATA[dsid]["ds"]
    n_run = len(idx)

    # 조건 커버리지 — 설계한 조건 조합이 빠짐없이 수집되었는가
    full = 1
    for f in ds["factors"]:
        full *= idx[f["key"]].nunique()
    lv = " × ".join(f"{f['name']} {idx[f['key']].nunique()}수준" for f in ds["factors"])
    cov = html.Div(style={"padding": "7px 10px", "marginBottom": "8px", "borderRadius": "6px",
                          "background": "#eef7ee" if n_run == full else "#fdf3e6",
                          "border": "1px solid " + ("#bcdcbc" if n_run == full else "#eccfa3"),
                          "fontSize": "12px"}, children=[
        html.B("조건 커버리지  "),
        f"{lv} = {full}조합 중 {n_run}런 수집 "
        + ("· 빠짐 없음" if n_run == full else f"· {full - n_run}개 조합 누락")])
    cols = ["태그", "원본 열 이름", "요소", "종류", "단위", "표시", "수집", "범위"]
    rows = [html.Tr([html.Th(c, style=TH) for c in cols])]
    for _, t in TAGS.iterrows():
        tid = t["tag_id"]
        s = st.loc[tid] if tid in st.index else None
        if s is None or not bool(s["in_data"]):
            coll, color = "데이터에 없음", "#c00"
        elif int(s["missing_runs"]):
            coll, color = f"{int(s['present_runs'])}/{n_run}런 (결측 {int(s['missing_runs'])})", "#b06000"
        elif bool(s["varying"]):
            coll, color = f"시계열 · {n_run}/{n_run}런", "#1a7f37"
        else:
            coll, color = f"상수 · {n_run}/{n_run}런", "#555"
        rows.append(html.Tr([
            html.Td(tid, style={"padding": "4px 6px", "fontWeight": "600"}),
            html.Td(str(t["source_column"]), style={"padding": "4px 6px",
                                                    "fontFamily": "Consolas, monospace"}),
            html.Td(str(t["element_id"]), style={"padding": "4px 6px"}),
            html.Td(KIND_KO.get(t["kind"], (t["kind"], "#777"))[0],
                    style={"padding": "4px 6px", "fontWeight": "600",
                           "color": KIND_KO.get(t["kind"], ("", "#777"))[1]}),
            html.Td(t["unit"], style={"padding": "4px 6px"}),
            html.Td("미사용" if t["kind"] == "superseded" else
                    {"sensor": "센서 패널", "setting": "설정 탭",
                     "none": "내부"}.get(t["panel"], t["panel"]),
                    style={"padding": "4px 6px",
                           "color": "#b06000" if t["kind"] == "superseded" else "#777"}),
            html.Td(coll, style={"padding": "4px 6px", "color": color}),
            html.Td(f"{s['min']} ~ {s['max']}" if s is not None else "",
                    style={"padding": "4px 6px", "color": "#666"}),
        ], style={"borderBottom": "1px solid #f2f2f2"}))
    return [cov,
            html.Div([
                f"원본 열 {len(TAGS)}개 전부. ",
                html.B("출처 구분이 중요합니다"),
                " — ",
                html.Span("계측", style={"color": "#1a7f37", "fontWeight": "700"}),
                "은 설비가 측정한 값, ",
                html.Span("전문가 라벨", style={"color": "#7b3fb8", "fontWeight": "700"}),
                "은 사람이 직접 지정한 값(AI 학습의 정답 후보), ",
                html.Span("제어 설정/설정 목표", style={"color": "#b06000", "fontWeight": "700"}),
                "는 런마다 고정된 상수입니다.",
            ], style={"fontSize": "12px", "color": "#666", "marginBottom": "8px"}),
            html.Table(rows, style={"width": "100%", "fontSize": "11.5px",
                                    "borderCollapse": "collapse"})]


# ------------------------------------------------------------
# [13] 런 설정 · 소재 탭 — 현재 런의 상수값
# ------------------------------------------------------------
@app.callback(Output("setting-tab", "children"),
              Input("ds", "value"), Input({"type": "factor", "key": ALL}, "value"),
              Input("sel-elem", "data"))
def show_setting(dsid, fvals, eid):
    ds = DATA[dsid]["ds"]
    if not fvals or len(fvals) != len(ds["factors"]):
        return html.Div("런 선택 준비 중")
    run_id = "_".join(f"{f['short']}{v}" for f, v in zip(ds["factors"], fvals))
    d = DATA[dsid]["runs"]
    d = d[d["run_id"] == run_id]
    if d.empty:
        return html.Div(f"{run_id} 런 없음")

    knob = {f["tag_id"] for f in ds["factors"] if f.get("tag_id")}
    out = []
    for key, label in [(e, ELEM[e]["name"]) for e in ELEM] + [(EQ["id"], EQ["name"])]:
        mine = TAGS[(TAGS["element_id"] == key) & (TAGS["panel"] == "setting")]
        if mine.empty:
            continue
        items = []
        for _, t in mine.iterrows():
            tid = t["tag_id"]
            v = d[tid].iloc[0] if tid in d.columns else "-"
            isknob = tid in knob
            items.append(html.Div(style={
                "padding": "5px 9px", "border": "1px solid " + ("#1a73e8" if isknob else "#e3e5e8"),
                "borderRadius": "6px", "background": "#eaf1fd" if isknob else "#fafbfc"}, children=[
                html.Div(t["name_ko"], style={"fontSize": "10.5px", "color": "#777"}),
                html.Div(f"{v} {t['unit'] if t['unit'] != '-' else ''}",
                         style={"fontSize": "13px", "fontWeight": "700"}),
                html.Div(tid + (" · 실험 조작변수" if isknob else ""),
                         style={"fontSize": "9.5px",
                                "color": "#1a73e8" if isknob else "#aaa"}),
            ]))
        out.append(html.Div(style={"marginBottom": "10px"}, children=[
            html.Div(label + ("  ◀ 선택됨" if key == eid else ""),
                     style={"fontSize": "12.5px", "fontWeight": "700", "marginBottom": "4px",
                            "color": "#e8112d" if key == eid else "#333"}),
            html.Div(items, style={"display": "flex", "gap": "7px", "flexWrap": "wrap"})]))
    legend = html.Div(style={"fontSize": "12px", "marginBottom": "8px"}, children=[
        html.Span(f"{run_id} 런의 상수값 · ", style={"color": "#666"}),
        html.Span("파란 테두리", style={"color": "#1a73e8", "fontWeight": "700"}),
        html.Span(" = 이번 실험에서 런마다 바꾼 인자(실험 조작변수). "
                  "나머지는 모든 런에서 고정된 값입니다.", style={"color": "#666"}),
    ])
    return [legend] + out


if __name__ == "__main__":
    print("[3] http://127.0.0.1:8050  (종료: Ctrl+C)")
    app.run(debug=False, port=8050)

# ============================================================
# 역할 : config/datasets.yaml + config/tags.csv 를 읽어 원본 xlsx 를 parquet 캐시로 합치고,
#        각 열이 실제로 어떻게 수집되고 있는지(변동/상수/결측)를 데이터에서 계산한다.
#
#        중요: tags.csv 는 "사람이 관리하는 매핑 선언"이고,
#              column_stats.csv 는 "데이터에서 계산된 사실"이다. 둘을 섞지 않는다.
#
# 입력 : config/datasets.yaml, config/tags.csv, Data/... (비공개 원본)
# 출력 : cache/<id>/runs.parquet        전체 런 통합 (원본 36개 열 전부)
#        cache/<id>/runs_index.csv      런 목록 + 조건 + 길이
#        cache/<id>/column_stats.csv    열별 수집 현황 (대시보드 '수집 현황' 패널이 읽음)
#        outputs/validate_<id>.csv      파일별 검증 결과
#        outputs/validate_<id>.png      확인용 그림
# ============================================================
import os, re, time
import pandas as pd
import yaml
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["font.family"] = "Malgun Gothic"      # 그림 안의 한글 깨짐 방지
plt.rcParams["axes.unicode_minus"] = False

ROOT = r"c:\Users\KIMM\research\myDT"
os.makedirs(os.path.join(ROOT, "outputs"), exist_ok=True)

# --- [1] 설정 읽기 ---------------------------------------------------
with open(os.path.join(ROOT, "config", "datasets.yaml"), encoding="utf-8") as f:
    DS = yaml.safe_load(f)["datasets"]
TAGS = pd.read_csv(os.path.join(ROOT, "config", "tags.csv"), encoding="utf-8")
col2tag = dict(zip(TAGS["source_column"], TAGS["tag_id"]))
print(f"[1] tags.csv 선언 태그 {len(TAGS)}개 "
      f"(sensor {sum(TAGS['panel']=='sensor')} / setting {sum(TAGS['panel']=='setting')} / "
      f"none {sum(TAGS['panel']=='none')})")

for ds in DS:
    if not ds.get("enabled", True):
        continue
    did = ds["id"]
    src = os.path.join(ROOT, ds["source"]["root"].replace("/", os.sep))
    cache_dir = os.path.join(ROOT, ds["cache"]["dir"].replace("/", os.sep))
    os.makedirs(cache_dir, exist_ok=True)
    rgx = re.compile(ds["filename_regex"])
    tcol = ds["time"]["column"]
    factors = ds["factors"]                 # 실험마다 다른 조건 인자 목록
    # 시간 열은 'ts' 로 고정 이름을 쓰므로 태그 매핑에서 제외한다
    ren = {k: v for k, v in col2tag.items() if k != tcol}

    if not os.path.isdir(src):
        print(f"\n[2] dataset={did}  원본 폴더 없음 -> 건너뜀 ({src})")
        continue
    files = sorted(f for f in os.listdir(src) if f.endswith(".xlsx"))
    print(f"\n[2] dataset={did}  파일 {len(files)}개  "
          f"factors={[f['key'] for f in factors]}")

    frames, index_rows, report_rows = [], [], []
    base_cols, unmapped_seen = None, set()
    t0 = time.time()

    for i, fn in enumerate(files, 1):
        m = rgx.search(fn)
        if not m:
            report_rows.append({"file": fn, "ok": False, "reason": "파일명 파싱 실패"})
            continue
        cond = {k: int(v) for k, v in m.groupdict().items()}
        # run_id 는 factors 로부터 만든다 (실험 종류가 달라도 같은 코드로 동작)
        run_id = "_".join(f"{f['short']}{cond[f['key']]}" for f in factors)

        df = pd.read_excel(os.path.join(src, fn))
        if base_cols is None:
            base_cols = list(df.columns)

        # tags.csv 에 선언되지 않은 열이 있으면 기록만 하고 넘어간다 (조용히 버리지 않음)
        unmapped_seen |= {c for c in df.columns if c not in col2tag and c != tcol}
        missing = [c for c in ren if c not in df.columns]

        # 원본 36개 열을 전부 보존하고 이름만 tag_id 로 바꾼다
        sub = df.rename(columns={tcol: "ts", **ren})
        sub["ts"] = pd.to_datetime(sub["ts"])
        sub.insert(0, "run_id", run_id)
        for k, v in cond.items():
            sub[k] = v
        frames.append(sub)

        dt = sub["ts"].diff().dt.total_seconds().dropna()
        index_rows.append({
            "run_id": run_id, **cond, "n_rows": len(sub),
            "t_start": sub["ts"].iloc[0], "t_end": sub["ts"].iloc[-1],
            "duration_s": round((sub["ts"].iloc[-1] - sub["ts"].iloc[0]).total_seconds(), 2),
            "dt_median_s": round(float(dt.median()), 4),
            "dt_max_s": round(float(dt.max()), 4),
            "n_cols_src": df.shape[1], "file": fn,
        })
        report_rows.append({
            "file": fn, "ok": len(missing) == 0, "n_rows": len(sub),
            "n_cols_src": df.shape[1],
            "cols_match_first": list(df.columns) == base_cols,
            "missing_cols": ";".join(str(x) for x in missing), "reason": "",
        })
        if i % 50 == 0 or i == len(files):
            print(f"    {i}/{len(files)}  ({time.time()-t0:.0f}s)")

    allrun = pd.concat(frames, ignore_index=True)

    # --- [3] 열별 수집 현황 계산 (선언이 아니라 실측) -------------------
    stat_rows = []
    for _, t in TAGS.iterrows():
        tid = t["tag_id"]
        col = "ts" if t["kind"] == "time" else tid
        if col not in allrun.columns:
            stat_rows.append({"tag_id": tid, "in_data": False, "present_runs": 0,
                              "missing_runs": len(index_rows), "varying_runs": 0,
                              "const_runs": 0, "dtype": "", "n_null": 0,
                              "n_unique": 0, "min": "", "max": "", "mean": ""})
            continue
        s = allrun[col]
        g = allrun.groupby("run_id")[col]
        nun = g.nunique(dropna=True)                       # 런 내 고유값 수
        allnull = g.apply(lambda x: x.isna().all())
        num = pd.to_numeric(s, errors="coerce")
        isnum = num.notna().any()
        stat_rows.append({
            "tag_id": tid, "in_data": True,
            "present_runs": int((~allnull).sum()),
            "missing_runs": int(allnull.sum()),
            "varying_runs": int((nun > 1).sum()),           # 런 내에서 값이 변하는 런 수
            "const_runs": int((nun == 1).sum()),
            "dtype": str(s.dtype),
            "n_null": int(s.isna().sum()),
            "n_unique": int(s.nunique(dropna=True)),
            "min": round(float(num.min()), 4) if isnum else str(s.dropna().min())[:24],
            "max": round(float(num.max()), 4) if isnum else str(s.dropna().max())[:24],
            "mean": round(float(num.mean()), 4) if isnum else "",
        })
    stats = pd.DataFrame(stat_rows)
    # 런의 과반에서 값이 변하면 '시계열', 아니면 '상수'로 판정
    stats["varying"] = stats["varying_runs"] > (len(index_rows) / 2)

    # --- [4] 저장 ----------------------------------------------------
    pq = os.path.join(cache_dir, "runs.parquet")
    allrun.to_parquet(pq, index=False)
    idx = pd.DataFrame(index_rows)
    idx.to_csv(os.path.join(ROOT, ds["cache"]["index"].replace("/", os.sep)),
               index=False, encoding="utf-8-sig")
    st_path = os.path.join(cache_dir, "column_stats.csv")
    stats.to_csv(st_path, index=False, encoding="utf-8-sig")
    rep = pd.DataFrame(report_rows)
    rep.to_csv(os.path.join(ROOT, "outputs", f"validate_{did}.csv"),
               index=False, encoding="utf-8-sig")

    print(f"[3] parquet : {allrun.shape[0]}행 x {allrun.shape[1]}열  "
          f"({os.path.getsize(pq)/1e6:.1f} MB)")
    print(f"[3] 수집현황: {st_path}")

    # --- [5] 검증 요약 ----------------------------------------------
    print(f"[4] 열 구조 전 파일 동일 : {bool(rep['cols_match_first'].all())}  "
          f"(원본 열 수 {sorted(idx['n_cols_src'].unique())})")
    print(f"[4] tags.csv 미선언 열   : {sorted(unmapped_seen) if unmapped_seen else '없음'}")
    print(f"[4] 데이터에 없는 태그   : "
          f"{list(stats.loc[~stats['in_data'], 'tag_id']) or '없음'}")
    print(f"[4] 샘플링 {1/idx['dt_median_s'].median():.2f} Hz / "
          f"런 길이 {idx['duration_s'].min():.1f}~{idx['duration_s'].max():.1f}s")
    print(f"[5] 시계열 판정 태그 ({int(stats['varying'].sum())}개):")
    for _, r in stats[stats["varying"]].iterrows():
        print(f"    {r['tag_id']:<18} 변동런 {r['varying_runs']:>3}/{len(idx)}  "
              f"범위 {r['min']} ~ {r['max']}")
    part = stats[(~stats["varying"]) & (stats["varying_runs"] > 0)]
    if len(part):
        print(f"[5] 일부 런에서만 변동 (주의):")
        for _, r in part.iterrows():
            print(f"    {r['tag_id']:<18} 변동런 {r['varying_runs']}/{len(idx)}")
    miss = stats[stats["missing_runs"] > 0]
    if len(miss):
        print(f"[5] 결측 있는 태그:")
        for _, r in miss.iterrows():
            print(f"    {r['tag_id']:<18} 결측런 {r['missing_runs']}/{len(idx)}")

    # --- [6] 확인용 그림 --------------------------------------------
    fig, ax = plt.subplots(1, 3, figsize=(15, 4))
    ax[0].hist(idx["dt_median_s"], bins=30, color="#2a6fdb")
    ax[0].set_title("런별 샘플링 간격 중앙값 (s)")
    sv = stats[stats["in_data"]].sort_values("varying_runs")
    ax[1].barh(sv["tag_id"], sv["varying_runs"], color="#2a6fdb")
    ax[1].set_title(f"태그별 '런 내 변동' 런 수 (전체 {len(idx)}런)")
    ax[1].tick_params(labelsize=6)
    # 조건 격자 히트맵 — factors 중 앞의 2개를 축으로, 첫 measured 태그를 값으로
    meas = [t for t in TAGS[TAGS["kind"] == "measured"]["tag_id"] if t in allrun.columns]
    if len(factors) >= 2 and meas:
        fy, fx, val = factors[0], factors[1], meas[0]
        piv = allrun.groupby([fy["key"], fx["key"]])[val].mean().unstack()
        im = ax[2].imshow(piv.values, aspect="auto", cmap="viridis")
        ax[2].set_xticks(range(len(piv.columns)), piv.columns)
        ax[2].set_yticks(range(len(piv.index)), piv.index)
        ax[2].set_title(f"조건별 {val} 평균")
        ax[2].set_xlabel(fx["name"]); ax[2].set_ylabel(fy["name"])
        fig.colorbar(im, ax=ax[2])
    else:
        ax[2].axis("off")
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "outputs", f"validate_{did}.png"), dpi=110)
    plt.close(fig)
    print(f"[6] 확인 그림 -> outputs/validate_{did}.png")

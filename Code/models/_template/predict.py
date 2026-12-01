# ============================================================
# AI 모델 추론 진입점 (템플릿)
#
# 역할 : 학습이 끝난 모델을 1회 추론한다. 학습 코드는 여기 두지 않는다(train.py 별도).
# 규칙 : 대시보드는 이 파일의 predict() 하나만 호출한다.
#        함수 이름·인자·반환 형식을 바꾸면 대시보드가 모델을 읽지 못한다.
#
# 입력 (inputs: dict)
#   inputs["ts"]       pandas.DataFrame
#                      - 열 = model.yaml 의 inputs.tags 에 선언한 tag_id
#                      - 추가 열 "ts" (datetime), "t_s" (런 시작부터의 경과 초)
#                      - 행 = model.yaml 의 inputs.window 규칙대로 잘린 구간
#   inputs["settings"] dict   예) {"tension_set": 5, "rewinder_set": 4, "speed_set": 150}
#   inputs["extra"]    dict   depends_on 에 적은 선행 모델의 출력
#                             예) {"autolabel_ss": {"schema": "label_segments", "data": {...}}}
#
# 입력 (params: dict)
#   model.yaml 에 적은 기본값 + 대시보드에서 사용자가 바꾼 값
#
# 출력 (dict)
#   {"schema": <model.yaml 의 output.schema 와 동일>, "data": {...}}
#   data 의 형식은 schema 별로 아래 네 가지 중 하나로 고정된다.
# ============================================================


def predict(inputs, params):
    df = inputs["ts"]
    # settings = inputs["settings"]
    # extra    = inputs.get("extra", {})

    # ---- 여기에 추론 로직 ----
    # 가중치는 artifacts/ 에서 읽는다. 모듈 로드 시점이 아니라
    # predict() 안에서 1회 캐싱하는 방식을 권장한다.
    score = [0.0] * len(df)

    return {
        "schema": "score_series",
        "data": {
            "t_s": df["t_s"].tolist(),
            "score": score,
            "threshold": params.get("threshold", 0.8),
        },
    }


# ============================================================
# 출력 형식 4종 — 그대로 복사해서 쓸 것
# ============================================================
#
# [1] label_segments  (구간 분류 / autolabeling)
# {"schema": "label_segments",
#  "data": {"labels": ["steady", "transient"],
#           "segments": [{"start_s": 0.0,  "end_s": 12.4, "label": "transient"},
#                        {"start_s": 12.4, "end_s": 98.1, "label": "steady"}]}}
#
# [2] score_series  (이상감지)
# {"schema": "score_series",
#  "data": {"t_s": [...], "score": [...], "threshold": 0.8}}
#
# [3] series  (조건 -> 신호 생성)
# {"schema": "series",
#  "data": {"t_s": [...], "values": {"TS01_TENSION": [...]}}}
#
# [4] params  (Kp/Ki 등 파라미터 최적화)
# {"schema": "params",
#  "data": {"recommend": {"RW_KP": 480, "RW_KI": 260},
#           "current":   {"RW_KP": 500, "RW_KI": 300},
#           "objective": {"name": "장력 표준편차", "before": 0.044, "after": 0.021}}}

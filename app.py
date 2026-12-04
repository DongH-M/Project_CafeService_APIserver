"""디저트 준비량 추천 화면 (Streamlit).

FastAPI 서버(http://127.0.0.1:8000)를 호출해서 결과를 보여 주기만 합니다.
판매량·재고량 계산과 입력값 검사는 서버가 하고, 이 화면은 서버가 준 값과 문구를 그대로 씁니다.
(시연 때 오류를 보여 줄 수 있도록 입력칸에서는 막지 않고, 서버의 안내 문구를 보여 줍니다.)

실행 순서 (자세한 설명은 README.md)
  1) API 서버 (프로젝트 폴더에서):  python -m uvicorn src.api:app --reload
  2) 이 화면 (프로젝트 폴더에서):   python -m streamlit run app.py
  - 서버 주소를 바꾸려면 환경변수 API_URL 을 설정합니다. (없으면 http://127.0.0.1:8000)
"""

import html
import os
from datetime import date

import altair as alt
import pandas as pd
import requests
import streamlit as st

# ── 설정 ─────────────────────────────────────────────────────────────
# FastAPI 서버 주소: 환경변수 API_URL 이 있으면 그 값, 없거나 비어 있으면 내 PC의 서버
# (이 화면을 실행하는 컴퓨터가 서버를 부르므로, 같은 PC에서 둘 다 켜면 127.0.0.1 그대로 두면 됨)
API_URL = (os.getenv("API_URL") or "").strip().rstrip("/") or "http://127.0.0.1:8000"
SERVER_OFF = "API 서버를 먼저 실행하세요"  # 서버가 꺼져 있을 때 안내 문구
SCREEN_ERROR = "화면을 그리는 중 문제가 생겼습니다. 새로고침 후 다시 시도해주세요."
NOT_ENOUGH_DATA = "데이터가 부족해 강수량을 예측 할 수 없습니다"  # 서버 문구의 앞부분 (src/forecast.py)
WEEKDAYS = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
WEEKDAY_KO = "월화수목금토일"  # 그래프 x축에 쓰는 한 글자 요일

# 서버 응답에 꼭 있어야 하는 값 (없으면 안내 후 멈춤)
STATUS_KEYS = ["mode", "predict_dates"]
PREDICT_KEYS = ["lines", "predicted_sales", "recommended_stock", "rain_mm"]
HISTORY_KEYS = ["weekday", "rain_mm", "dessert_sales"]

# 강수 구간 (팀 확정 기준) — 경계 숫자는 여기 두 개만 고치면 그래프·카드에 모두 반영됨
#   비 없음: RAIN_NONE_MM 이하 (0mm)
#   약한 비: RAIN_NONE_MM 초과 ~ RAIN_HEAVY_MM 미만 (0mm 초과 10mm 미만)
#   강한 비: RAIN_HEAVY_MM 이상 (10mm 이상, 10mm 딱 맞는 날도 강한 비)
# 구간은 그래프 비교와 화면 표시용이고, 예측은 서버가 강수량 숫자 그대로 계산함
RAIN_NONE_MM = 0
RAIN_HEAVY_MM = 10
RAIN_NAMES = ["비 없음", "약한 비", "강한 비"]  # 결과 카드에 쓰는 짧은 이름
RAIN_ICONS = ["☀️", "🌦️", "🌧️"]  # 결과 카드의 예상 강수량 앞 아이콘 (구간 순서와 같음)
RAIN_BINS = [  # 그래프 범례 이름 (경계 숫자를 위 상수에서 가져옴)
    f"{RAIN_NAMES[0]} ({RAIN_NONE_MM}mm)",
    f"{RAIN_NAMES[1]} ({RAIN_HEAVY_MM}mm 미만)",
    f"{RAIN_NAMES[2]} ({RAIN_HEAVY_MM}mm 이상)",
]
RAIN_COLORS = ["#84b9f3", "#2370cd", "#0e3d7e"]  # 막대 색 (연한 파랑 → 진한 파랑, 비가 많을수록 진하게)


class ApiError(Exception):
    """API 호출이 실패했을 때 화면에 보여 줄 문구와 상태 코드를 담는 오류."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code  # 서버가 준 코드 (서버에 연결조차 못 했으면 None)


# ── API 호출 ─────────────────────────────────────────────────────────
def call_api(path: str, params: dict | None = None) -> dict:
    """서버를 호출해 JSON을 돌려줍니다. 실패하면 화면용 문구로 ApiError를 냅니다."""
    try:
        res = requests.get(API_URL + path, params=params, timeout=15)
    except requests.ConnectionError:
        # 서버가 꺼져 있거나 주소가 틀림
        raise ApiError(SERVER_OFF)
    except requests.Timeout:
        raise ApiError("서버 응답이 늦습니다. 잠시 후 다시 시도해주세요.")
    except requests.RequestException:
        raise ApiError("서버에 요청하지 못했습니다. 잠시 후 다시 시도해주세요.")

    try:
        body = res.json()
    except ValueError:
        body = {}  # JSON이 아닌 응답 (예: 500 Internal Server Error)

    if res.status_code == 200:
        if not isinstance(body, dict):
            raise ApiError("서버 응답을 읽지 못했습니다. 잠시 후 다시 시도해주세요.", 200)
        return body

    # 오류(400/404/502/503 등): 서버가 준 문구(detail)를 그대로 보여 줌
    #  - 400 날짜 범위 밖: "당일 기준으로 +3일내의 날짜를 입력하시오"
    #  - 400/404 예보 부족: "데이터가 부족해 강수량을 예측 할 수 없습니다. 나중에 다시 시도해주세요."
    #  - 503 샘플 없음: "샘플 파일 data/sample/forecast_sample.csv 가 없습니다."
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, str) and detail:
        raise ApiError(detail, res.status_code)
    if res.status_code == 422:
        # FastAPI 기본 형식 오류는 목록으로 오므로 짧게 안내
        raise ApiError("입력 형식이 올바르지 않습니다. 날짜와 수량을 다시 확인해주세요.", 422)
    raise ApiError(
        f"서버 오류가 발생했습니다. (코드 {res.status_code}) API 서버 창의 오류 메시지를 확인하세요.",
        res.status_code,
    )


def missing_keys(data: dict, keys: list[str]) -> list[str]:
    """data 에 없는 값 이름 목록을 돌려줍니다."""
    return [k for k in keys if k not in data]


def show_server_off_help() -> None:
    """서버가 꺼져 있을 때 실행 명령을 함께 안내합니다."""
    st.info("프로젝트 폴더에서 아래 명령으로 서버를 켠 뒤 이 화면을 새로고침하세요.")
    st.code("python -m uvicorn src.api:app --reload", language="powershell")


# ── 화면 꾸미기 (모바일에서도 보기 좋게) ─────────────────────────────
CSS = """
<style>
/* 적정 재고량 강조 카드 */
.stock-card {
    border: 2px solid #2370cd;
    background: rgba(35, 112, 205, 0.08);
    border-radius: 16px;
    padding: 1.2rem 1rem;
    text-align: center;
    margin: 0.5rem 0 1rem 0;
}
.stock-card .label { font-size: 1.05rem; font-weight: 600; opacity: 0.85; }
.stock-card .value {
    font-size: clamp(3.2rem, 16vw, 5rem);  /* 화면 폭에 맞춰 글자 크기 조절 */
    font-weight: 800;
    line-height: 1.1;
    color: #2370cd;
}
.stock-card .value small { font-size: 0.4em; font-weight: 700; }
/* 숫자 앞 "총": 숫자 뒤 "개"와 같은 크기·굵기·색 */
.stock-card .value .total { font-size: 0.4em; font-weight: 700; margin-right: 0.15em; }
/* 증감 문구 (서버 문구 그대로): 숫자 바로 아래에 굵고 크게 */
.stock-card .adjust { font-size: 1.4rem; font-weight: 800; margin-top: 0.4rem; }
/* 증감 문구 색: 더 준비 = 주황, 줄이세요 = 초록, 평소대로 = 노랑 */
.stock-card .adjust.more { color: #e8590c; }
.stock-card .adjust.less { color: #2f9e44; }
/* 평소대로 노랑: 밝은 테마(또는 테마를 모를 때)는 진한 노랑, 어두운 테마는 밝은 노랑 */
.stock-card .adjust.same { color: #a67c00; }
.stock-card .adjust.same.on-dark { color: #fcc419; }
</style>
"""


# ── 1. 입력과 예측 결과 ─────────────────────────────────────────────
# 이 부분은 진행이 불가능하면 st.stop()으로 멈춥니다.
# 그래프는 이미 먼저 그려 두었기 때문에(맨 아래 '화면 그리기' 참고) 멈춰도 그래프는 남습니다.
def show_predict_section() -> None:
    # 서버 상태 확인: 지금 모드와 입력 가능한 날짜(내일 ~ 3일 뒤)를 받아 옴
    try:
        status = call_api("/status")
    except ApiError as e:
        st.error(str(e))
        if str(e) == SERVER_OFF:
            show_server_off_help()
        st.stop()

    missing = missing_keys(status, STATUS_KEYS)
    if missing:
        st.error(f"서버 상태 정보(/status)에 필요한 값이 없습니다: {', '.join(missing)}")
        st.info("API 서버(src/api.py)가 최신 버전인지 확인하고 서버를 다시 실행하세요.")
        st.stop()

    try:
        first_day = date.fromisoformat(status["predict_dates"][0])
        last_day = date.fromisoformat(status["predict_dates"][-1])
    except (IndexError, TypeError, ValueError):
        st.error("서버가 알려 준 예측 가능 날짜(predict_dates)를 읽지 못했습니다.")
        st.info("API 서버(src/api.py)가 최신 버전인지 확인하고 서버를 다시 실행하세요.")
        st.stop()

    is_sample = status["mode"] == "sample"
    st.caption(f"예측 가능한 날짜: {first_day} ~ {last_day} (내일 ~ 3일 뒤)")
    if is_sample:
        st.caption("ℹ️ 인증키가 없어 저장된 샘플 예보로 계산합니다. (실제 그날 날씨가 아닐 수 있어요)")

    # 날짜칸의 처음 값(내일)을 미리 넣어 둠.
    # value=None 으로 만들어야 사용자가 날짜를 지울 수 있어서, 처음 값은 session_state로 넣음.
    if "picked_date" not in st.session_state:
        st.session_state["picked_date"] = first_day

    # 입력: 날짜와 수량을 화면에서 막지 않음 → 범위 밖이면 서버 문구로 안내
    with st.form("predict_form"):
        picked = st.date_input(
            "날짜 (내일 ~ 3일 뒤)",
            value=None,  # 비울 수 있게 함 (처음 값은 위에서 넣은 내일)
            key="picked_date",
            format="YYYY-MM-DD",
        )
        usual_qty = st.number_input(
            "평소 준비 수량 (개, 선택)",
            step=1,
            value=None,  # 비워 두면 입력하지 않은 것으로 처리
            placeholder="비워 두어도 됩니다",
        )
        submitted = st.form_submit_button("준비량 알아보기", type="primary", width="stretch")

    # 날짜를 지운 상태: 서버에 묻지 않고 안내만 (버튼을 눌렀든 화면이 다시 그려졌든 같음)
    if not isinstance(picked, date):
        st.info("날짜를 선택해 주세요. (예측 가능한 날짜: 내일 ~ 3일 뒤)")
        return

    if not submitted:
        return

    params = {"date": picked.isoformat()}
    # 평소 준비 수량 0 → 빈칸과 똑같이 처리: 서버에 보내지 않음 (증감 문구가 생략됨, 안내 문구 없음)
    if usual_qty is not None and int(usual_qty) != 0:
        params["usual_qty"] = int(usual_qty)  # 음수도 그대로 보냄 (서버가 '입력 안 함'으로 처리)

    try:
        with st.spinner("예보를 확인하는 중..."):
            result = call_api("/predict", params)
    except ApiError as e:
        st.error(str(e))
        if str(e) == SERVER_OFF:
            show_server_off_help()
        elif e.status_code == 503 and "샘플" in str(e):
            # 샘플 예보 파일(data/sample/forecast_sample.csv)이 없음
            st.info("data/sample 폴더에 forecast_sample.csv가 있는지 확인하세요.")
        elif is_sample and e.status_code in (400, 404) and str(e).startswith(NOT_ENOUGH_DATA):
            # 샘플 모드에서 예보가 0건 → 샘플 파일의 열 이름이 바뀌었을 수 있음
            st.info(
                "샘플 모드에서 이 문구가 나오면 data/sample/forecast_sample.csv의 "
                "열 이름(day_offset, fcst_time, PCP)이 맞는지 확인하세요."
            )
        st.stop()

    missing = missing_keys(result, PREDICT_KEYS)
    if missing:
        st.error(f"예측 결과(/predict)에 필요한 값이 없습니다: {', '.join(missing)}")
        st.info("API 서버(src/api.py)가 최신 버전인지 확인하고 서버를 다시 실행하세요.")
        st.stop()

    show_result(result, usual_qty)


def adjust_color(line: str) -> str:
    """서버 증감 문구의 글자를 보고 색 이름(CSS class)을 고릅니다. (계산하지 않고 문구만 봄)"""
    if "더 준비하세요" in line:
        return "more"  # 주황
    if "줄이세요" in line:
        return "less"  # 초록
    if "평소대로" in line:
        # 노랑: 밝은 배경에서는 밝은 노랑이 안 보여서 테마에 따라 진하기를 바꿈
        return "same on-dark" if is_dark_theme() else "same"
    return ""  # 예상하지 못한 문구는 기본 글자색


def is_dark_theme() -> bool:
    """지금 화면이 어두운 테마면 True. 알 수 없으면 False (밝은 테마로 보고 진한 노랑을 씀)."""
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return False


def show_result(result: dict, usual_qty: int | None) -> None:
    """서버가 준 예측 결과를 그대로 보여 줍니다."""
    try:
        lines = [html.escape(str(x)) for x in result["lines"]]  # 서버가 만든 안내 문구
        stock = int(result["recommended_stock"])
        sales = int(result["predicted_sales"])
        rain = float(result["rain_mm"])
    except (TypeError, ValueError):
        lines = []
    if len(lines) < 2:
        st.error("예측 결과의 값 형식이 올바르지 않습니다.")
        st.info("API 서버(src/api.py)가 최신 버전인지 확인하고 서버를 다시 실행하세요.")
        st.stop()
    # 서버 lines 의 순서 (src/api.py make_messages):
    #   lines[0]  = "20xx년 x월 x일 x요일"
    #   lines[1]  = "디저트 n개 판매 예상"  → 아래 '예상 판매량'과 겹쳐서 따로 쓰지 않음
    #   lines[2]  = 증감 문구 "○개 더 준비하세요!" / "○개 줄이세요!" / "평소대로 준비하세요!"
    #               (평소 준비량이 비었거나 음수면 서버가 이 줄을 빼고 보냄)
    #   lines[-1] = "총 m개 준비하세요"  → 카드의 "총 m개"로 보여 주므로 따로 쓰지 않음
    adjust_lines = lines[2:-1]  # 증감 문구 (없으면 빈 목록)

    # 음수 평소 준비량 안내 (서버가 입력하지 않은 것으로 처리함)
    if usual_qty is not None and usual_qty < 0:
        st.info("음수는 입력하지 않은 것으로 처리했어요")

    # 1) 적정 재고량 카드: 날짜·요일 → "총 m개" → 증감 문구(있을 때만)
    adjust_html = "".join(
        f'<div class="adjust {adjust_color(line)}">{line}</div>' for line in adjust_lines
    )
    st.markdown(
        f"""
        <div class="stock-card">
          <div class="label">{lines[0]} · 적정 재고량</div>
          <div class="value"><span class="total">총</span>{stock}<small>개</small></div>
          {adjust_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 2) 예상 판매량, 예상 강수량
    c1, c2 = st.columns(2)
    c1.metric("예상 판매량", f"{sales}개")
    level = rain_level(rain)
    c2.metric("예상 강수량", f"{RAIN_ICONS[level]} {rain:g}mm · {RAIN_NAMES[level]}")  # 예: ☀️ 0mm · 비 없음

    # (카드 아래 목록은 없앰: 날짜·증감·"총 m개"는 카드에, 판매 예상은 위 '예상 판매량'에 있음)
    if result.get("rain_source"):
        st.caption(f"강수량 출처: {result['rain_source']}")


# ── 2. 과거 기록 그래프: 요일 × 강수 구간별 평균 판매량 ───────────────
# 이 부분은 st.stop() 대신 return 으로 멈춥니다.
# (st.stop()은 화면 전체를 멈춰서 예측 부분까지 안 그려지기 때문)
HISTORY_FAIL = "과거 판매 기록을 불러오지 못했습니다. data 폴더에 sales_rain.csv가 있는지 확인하세요"


def rain_level(mm: float) -> int:
    """일강수량의 구간 번호: 0 = 비 없음, 1 = 약한 비, 2 = 강한 비 (경계는 위 상수)."""
    if mm <= RAIN_NONE_MM:
        return 0
    if mm < RAIN_HEAVY_MM:
        return 1
    return 2  # 10mm 이상 (10mm 포함)


def rain_bin(mm: float) -> str:
    """그래프 범례에 쓰는 구간 이름 (예: '강한 비 (10mm 이상)')."""
    return RAIN_BINS[rain_level(mm)]


def show_history_section() -> None:
    st.subheader("📊 날씨별 요일 평균 판매량")
    st.caption("2024 ~ 2025년 실제 판매 기록입니다. 비가 오면 판매량이 얼마나 줄었는지 비교해 보세요.")

    # 과거 기록 받기 (파일 이름을 바꾸고 새로고침하면 바로 반영되도록 저장해 두지 않음)
    try:
        body = call_api("/history")
    except ApiError as e:
        if str(e) == SERVER_OFF:
            st.error("과거 판매 기록을 불러오지 못했습니다. API 서버를 먼저 실행하세요")
        else:
            # sales_rain.csv 가 없으면 서버가 500 오류를 줌
            st.error(HISTORY_FAIL)
        return

    items = body.get("items")
    if not isinstance(items, list):
        st.error("과거 기록(/history) 응답에 필요한 값이 없습니다: items")
        st.info("API 서버(src/api.py)가 최신 버전인지 확인하고 서버를 다시 실행하세요.")
        return
    if not items:
        # 서버는 빈 칸·이상한 값이 있는 행을 건너뜀 → 열 이름이 바뀌면 모든 행이 빠져 0건이 됨
        st.error("과거 판매 기록이 0건입니다.")
        st.info(
            "data/sales_rain.csv의 열 이름(날짜, 요일, 관측소, 일강수량(mm), 디저트개수)이 "
            "맞는지 확인하세요."
        )
        return

    df = pd.DataFrame(items)
    missing = [k for k in HISTORY_KEYS if k not in df.columns]
    if missing:
        st.error(f"과거 기록에 필요한 값이 없습니다: {', '.join(missing)}")
        st.info("API 서버(src/api.py)가 최신 버전인지 확인하고 서버를 다시 실행하세요.")
        return

    # 숫자가 아니거나 요일이 이상한 행은 건너뜀
    df["rain_mm"] = pd.to_numeric(df["rain_mm"], errors="coerce")
    df["dessert_sales"] = pd.to_numeric(df["dessert_sales"], errors="coerce")
    df = df.dropna(subset=["rain_mm", "dessert_sales"])
    df = df[df["weekday"].isin(WEEKDAYS) & (df["rain_mm"] >= 0)]
    if df.empty:
        st.error("과거 판매 기록에 그래프로 그릴 수 있는 값이 없습니다.")
        st.info("data/sales_rain.csv의 요일·일강수량·디저트개수 값이 올바른지 확인하세요.")
        return

    df["강수 구간"] = df["rain_mm"].apply(rain_bin)
    summary = (
        df.groupby(["weekday", "강수 구간"])
        .agg(평균판매량=("dessert_sales", "mean"), 일수=("dessert_sales", "size"))
        .reset_index()
        .rename(columns={"weekday": "요일"})
    )
    summary["평균판매량"] = summary["평균판매량"].round(1)
    summary["요일약자"] = summary["요일"].str[0]  # "월요일" → "월" (모바일에서 글자 겹침 방지)

    chart = (
        alt.Chart(summary)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X("요일약자:N", sort=list(WEEKDAY_KO), title="요일", axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("강수 구간:N", sort=RAIN_BINS),
            y=alt.Y("평균판매량:Q", title="평균 판매량 (개)"),
            color=alt.Color(
                "강수 구간:N",
                sort=RAIN_BINS,
                scale=alt.Scale(domain=RAIN_BINS, range=RAIN_COLORS),
                legend=alt.Legend(title=None, orient="top", direction="horizontal", labelLimit=200),
            ),
            tooltip=[
                alt.Tooltip("요일:N"),
                alt.Tooltip("강수 구간:N"),
                alt.Tooltip("평균판매량:Q", title="평균 판매량(개)", format=".1f"),
                alt.Tooltip("일수:Q", title="기록 일수"),
            ],
        )
        .properties(height=340)
    )
    st.altair_chart(chart, width="stretch")

    # 표로도 볼 수 있게 (색을 구분하기 어려운 경우 대비)
    with st.expander("표로 보기"):
        table = summary.pivot(index="요일", columns="강수 구간", values="평균판매량")
        table = table.reindex(index=WEEKDAYS, columns=RAIN_BINS)
        st.dataframe(table, width="stretch")
        st.caption("값이 비어 있으면 그 요일·강수 구간의 기록이 없는 것입니다.")


# ── 화면 그리기 ─────────────────────────────────────────────────────
st.set_page_config(page_title="디저트 준비량 추천", page_icon="🍰", layout="centered")
st.markdown(CSS, unsafe_allow_html=True)
st.title("🍰 디저트 준비량 추천")
st.caption("비 예보와 요일로 내일 ~ 3일 뒤 디저트를 얼마나 준비할지 알려 드려요.")

# 화면 자리를 먼저 나눠 둠: 위 = 예측, 아래 = 그래프
predict_area = st.container()
st.divider()
history_area = st.container()

# 그래프를 '먼저' 그림 → 예측 부분이 st.stop()으로 멈춰도 그래프는 이미 화면에 있음.
# 예상하지 못한 오류가 나도 빨간 Traceback 대신 안내 문구만 보여 줌.
# (st.stop()은 Exception이 아니어서 except Exception 에 잡히지 않고 그대로 동작함)
with history_area:
    try:
        show_history_section()
    except Exception:
        st.error(SCREEN_ERROR)

with predict_area:
    try:
        show_predict_section()
    except Exception:
        st.error(SCREEN_ERROR)

"""모델 성능 검증: 요일 + 강수량 회귀모델 vs 요일별 평균 기준모델.

- 학습 기간: 2024-01-01 ~ 2025-09-30 (평가 기간은 학습에 쓰지 않음)
- 평가 기간: 2025-10-01 ~ 2025-12-31 (영업일 91일)
- 비교 지표: MAE (평균절대오차) = |실제 판매량 - 예측 판매량| 의 평균
- 통과 기준: 회귀모델 MAE < 기준모델 MAE

실행 (프로젝트 폴더에서): python src/evaluate.py
(추가 패키지 없이 파이썬 기본 기능만 씁니다)
"""

import csv
import sys
from datetime import date
from pathlib import Path

# CSV 경로: 이 파일(src/evaluate.py)의 한 단계 위 = 프로젝트 폴더의 data 폴더 (고정 경로 금지)
CSV_PATH = Path(__file__).parent.parent / "data" / "sales_rain.csv"

TRAIN_END = date(2025, 9, 30)  # 이 날까지 학습
TEST_START = date(2025, 10, 1)  # 이 날부터 평가
TEST_END = date(2025, 12, 31)


def load_rows() -> list[dict]:
    """판매 기록 CSV를 읽습니다. 빈 칸이나 이상한 값이 있는 행은 건너뜁니다."""
    rows = []
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                rows.append(
                    {
                        "date": date.fromisoformat(r["날짜"].strip()),
                        "weekday": r["요일"].strip(),
                        "rain": float(r["일강수량(mm)"]),
                        "sales": float(r["디저트개수"]),
                    }
                )
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
    return rows


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def weekday_means(rows: list[dict], key: str) -> dict[str, float]:
    """요일별로 key 값(판매량 또는 강수량)의 평균을 구합니다."""
    groups: dict[str, list[float]] = {}
    for r in rows:
        groups.setdefault(r["weekday"], []).append(r[key])
    return {wd: mean(vals) for wd, vals in groups.items()}


def fit_regression(rows: list[dict]) -> tuple[dict[str, float], float]:
    """판매량 = 요일별 기준값 + 기울기 × 강수량 을 최소제곱법으로 추정합니다.

    요일마다 기준값이 따로 있으므로, 각 요일 평균을 뺀 값끼리 기울기를 구합니다.
    - 기울기 = Σ(강수량 편차 × 판매량 편차) / Σ(강수량 편차²)
    - 요일별 기준값 = 그 요일 판매량 평균 - 기울기 × 그 요일 강수량 평균
    """
    sales_mean = weekday_means(rows, "sales")
    rain_mean = weekday_means(rows, "rain")

    top = sum((r["rain"] - rain_mean[r["weekday"]]) * (r["sales"] - sales_mean[r["weekday"]]) for r in rows)
    bottom = sum((r["rain"] - rain_mean[r["weekday"]]) ** 2 for r in rows)
    slope = top / bottom

    base = {wd: sales_mean[wd] - slope * rain_mean[wd] for wd in sales_mean}
    return base, slope


def predict_regression(base: dict[str, float], slope: float, weekday: str, rain: float) -> int:
    """API(src/api.py)와 같은 방식: 0보다 작으면 0, 사사오입 반올림."""
    raw = max(base[weekday] + slope * rain, 0.0)
    return int(raw + 0.5)


def main() -> int:
    rows = load_rows()
    train = [r for r in rows if r["date"] <= TRAIN_END]
    test = [r for r in rows if TEST_START <= r["date"] <= TEST_END]

    # 1) 기준모델: 학습 기간의 요일별 평균 판매량을 그대로 예측값으로 씀
    baseline = weekday_means(train, "sales")
    baseline_mae = mean([abs(r["sales"] - baseline[r["weekday"]]) for r in test])

    # 2) 회귀모델: 학습 기간으로 요일별 기준값과 강수량 기울기를 추정
    base, slope = fit_regression(train)
    reg_mae = mean([abs(r["sales"] - predict_regression(base, slope, r["weekday"], r["rain"])) for r in test])

    print("=== 모델 성능 검증 ===")
    print(f"학습 기간: 2024-01-01 ~ {TRAIN_END} ({len(train)}일)")
    print(f"평가 기간: {TEST_START} ~ {TEST_END} ({len(test)}일)")
    print(f"회귀식(학습 기간 추정): 판매량 = 요일별 기준값 {slope:+.6f} × 강수량(mm)")
    print()
    print(f"기준모델 (요일별 평균)     MAE = {baseline_mae:.2f}개")
    print(f"회귀모델 (요일 + 강수량)   MAE = {reg_mae:.2f}개")
    print(f"차이: {baseline_mae - reg_mae:.2f}개 ({(baseline_mae - reg_mae) / baseline_mae:.1%} 감소)")
    print()

    if reg_mae < baseline_mae:
        print("결과: 통과 (회귀모델 MAE < 기준모델 MAE)")
        return 0
    print("결과: 실패 (회귀모델 MAE >= 기준모델 MAE)")
    return 1


if __name__ == "__main__":
    sys.exit(main())

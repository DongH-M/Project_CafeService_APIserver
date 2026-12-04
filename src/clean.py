"""카페 판매 CSV를 정리하고 서울 일강수량 엑셀과 날짜 기준으로 결합합니다.

설치: python -m pip install openpyxl
실행 (프로젝트 폴더에서): python src/clean.py
입력: cafe_sales_2024_2025(1).csv, seoul_daily_rainfall_2024-2025.xlsx (실행한 폴더 기준, --cafe / --weather 로 바꿀 수 있음)
출력: cafe_sales_cleaned_2024-2025.csv, seoul_rainfall_cafe_dessert_2024-2025.xlsx
"""

import argparse
import csv
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook

CAFE_HEADERS = ("날짜", "요일", "디저트개수")
WEATHER_HEADERS = ("날짜", "요일", "관측소", "일강수량(mm)")
WEEKDAYS = ("월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일")


def normalize_weekday(value):
    """CSV의 '월'과 엑셀의 '월요일'을 같은 표기로 맞춥니다."""
    return value.strip().removesuffix("요일") + "요일"


def clean_cafe_sales(path):
    """원본에서 날짜·요일·디저트 판매량만 골라 정리합니다."""
    sales_by_date = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        needed = {"날짜", "요일", "디저트_개"}
        if not needed.issubset(reader.fieldnames or []):
            raise ValueError("카페 CSV에 날짜, 요일, 디저트_개 열이 필요합니다.")

        for row in reader:
            try:
                day = date.fromisoformat(row["날짜"].strip())
                weekday = normalize_weekday(row["요일"])
                count = int(row["디저트_개"])
                if weekday not in WEEKDAYS or count < 0:
                    raise ValueError
            except (ValueError, TypeError, AttributeError):
                raise ValueError(f"카페 CSV {reader.line_num}행의 날짜·요일·판매량을 확인하세요.") from None

            if day in sales_by_date:
                raise ValueError(f"카페 CSV 날짜 중복 ({day})")
            sales_by_date[day] = (weekday, count)
    return dict(sorted(sales_by_date.items()))


def join_with_rainfall(path, sales_by_date):
    """두 파일에 모두 있는 날짜만 남기고, 그 날짜의 요일을 대조합니다."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    joined_rows = []
    seen_dates = set()
    try:
        rows = workbook.active.values
        if tuple(next(rows, ())) != WEATHER_HEADERS:
            raise ValueError("강수량 엑셀에 날짜, 요일, 관측소, 일강수량(mm) 열이 필요합니다.")

        for day, weekday, station, rainfall in rows:
            if day is None:
                continue
            if isinstance(day, datetime):
                day = day.date()
            elif not isinstance(day, date):
                day = date.fromisoformat(str(day).strip())
            if day in seen_dates:
                raise ValueError(f"강수량 엑셀 날짜 중복 ({day})")
            seen_dates.add(day)
            if day not in sales_by_date:
                continue

            cafe_weekday, count = sales_by_date[day]
            weather_weekday = normalize_weekday(weekday)
            if weather_weekday != cafe_weekday:
                raise ValueError(f"요일 불일치 ({day}) 강수량 엑셀={weather_weekday}, 카페 CSV={cafe_weekday}")
            joined_rows.append((day, weather_weekday, station, rainfall, count))
    finally:
        workbook.close()

    if not joined_rows:
        raise ValueError("두 파일에 공통으로 있는 날짜가 없습니다.")
    return sorted(joined_rows)


def save_cleaned_csv(path, sales_by_date):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(CAFE_HEADERS)
        for day, (weekday, count) in sales_by_date.items():
            writer.writerow((day.isoformat(), weekday, count))


def save_joined_excel(path, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "서울 일강수량"
    sheet.append((*WEATHER_HEADERS, "디저트개수"))
    for row_number, row in enumerate(rows, start=2):
        sheet.append(row)
        sheet.cell(row_number, 1).number_format = "yyyy-mm-dd"
        sheet.cell(row_number, 4).number_format = "0.0"
    for column, width in zip("ABCDE", (16, 13, 13, 18, 16)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    workbook.save(path)
    workbook.close()


def main():
    parser = argparse.ArgumentParser(description="카페 판매 CSV 정리와 서울 일강수량 결합")
    parser.add_argument("--cafe", type=Path, default=Path("cafe_sales_2024_2025(1).csv"))
    parser.add_argument("--weather", type=Path, default=Path("seoul_daily_rainfall_2024-2025.xlsx"))
    parser.add_argument("--cleaned", type=Path, default=Path("cafe_sales_cleaned_2024-2025.csv"))
    parser.add_argument("--output", type=Path, default=Path("seoul_rainfall_cafe_dessert_2024-2025.xlsx"))
    args = parser.parse_args()

    try:
        if len({p.resolve() for p in (args.cafe, args.weather, args.cleaned, args.output)}) != 4:
            raise ValueError("입력 파일과 출력 파일은 각각 다른 경로여야 합니다.")
        cafe_sales = clean_cafe_sales(args.cafe)
        joined_rows = join_with_rainfall(args.weather, cafe_sales)
        save_cleaned_csv(args.cleaned, cafe_sales)
        save_joined_excel(args.output, joined_rows)
    except (OSError, ValueError) as error:
        raise SystemExit(f"[오류] {error}") from None

    print(f"카페 데이터 정리 ({len(cafe_sales)}행) {args.cleaned}")
    print(f"강수량과 결합 ({len(joined_rows)}행) {args.output}")


if __name__ == "__main__":
    main()

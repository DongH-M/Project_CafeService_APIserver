"""기상청 ASOS 일자료 API로 서울 일강수량을 받아 엑셀로 저장합니다.

실행 (프로젝트 폴더에서): python src/collect.py   → 실행한 폴더에 seoul_daily_rainfall_2024-2025.xlsx 저장
API 키: 환경변수 DATA_GO_KR_API_KEY에 공공데이터포털 Decoding 키 설정
"""

import json
import os
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from openpyxl import Workbook

API_URL = "https://apis.data.go.kr/1360000/AsosDalyInfoService/getWthrDataList"
START_DATE = date(2024, 1, 1)
END_DATE = date(2025, 12, 31)
STATION_ID = "108"
WEEKDAYS = ("월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일")
OUTPUT_FILE = Path("seoul_daily_rainfall_2024-2025.xlsx")


def api_error_code(raw):
    """공공데이터포털의 JSON 또는 XML 오류 응답에서 오류 코드만 읽습니다."""
    try:
        payload = json.loads(raw)
        return payload["OpenAPI_ServiceResponse"]["cmmMsgHeader"]["returnReasonCode"]
    except (ValueError, KeyError, TypeError):
        try:
            return ET.fromstring(raw).findtext(".//returnReasonCode")
        except ET.ParseError:
            return None


def request_page(api_key, page):
    params = {
        "serviceKey": api_key,
        "pageNo": page,
        "numOfRows": 800,
        "dataType": "json",
        "dataCd": "ASOS",
        "dateCd": "DAY",
        "startDt": START_DATE.strftime("%Y%m%d"),
        "endDt": END_DATE.strftime("%Y%m%d"),
        "stnIds": STATION_ID,
    }
    # Decoding 키를 전달하면 urlencode가 쿼리 문자열을 인코딩합니다.
    try:
        with urlopen(f"{API_URL}?{urlencode(params)}", timeout=20) as response:
            raw = response.read()
    except HTTPError as error:
        code = api_error_code(error.read())
        detail = f", API 오류 코드 {code}" if code else ""
        raise RuntimeError(f"HTTP 오류 {error.code}{detail}") from None
    except (URLError, TimeoutError):
        raise RuntimeError("기상청 API에 연결하지 못했습니다. 네트워크 상태를 확인하세요.") from None

    try:
        data = json.loads(raw)
        payload = data["response"]
        code = payload["header"]["resultCode"]
    except (ValueError, KeyError, TypeError):
        code = api_error_code(raw)
        detail = f" (API 오류 코드 {code})" if code else ""
        raise RuntimeError(f"기상청 API 응답을 읽을 수 없습니다{detail}.") from None

    if code != "00":
        raise RuntimeError(f"기상청 API 오류 코드 {code}")
    return payload["body"]


def fetch_rainfall(api_key):
    """응답에서 날짜, 요일, 관측소, 일강수량을 추출합니다."""
    rows = []
    page = 1
    while True:
        body = request_page(api_key, page)
        items = (body.get("items") or {}).get("item", [])
        if isinstance(items, dict):
            items = [items]
        if not items:
            raise ValueError(f"ASOS 응답의 {page}페이지에 관측 자료가 없습니다.")

        for item in items:
            day = date.fromisoformat(item["tm"])
            if str(item["stnId"]) != STATION_ID:
                raise ValueError(f"{day}의 관측소 번호가 108이 아닙니다.")
            rain = item["sumRn"]
            # 이전 엑셀과 같이 빈 강수량 값은 숫자 0mm로 저장합니다.
            rain_mm = 0.0 if rain is None or not str(rain).strip() else float(rain)
            rows.append((day, WEEKDAYS[day.weekday()], item["stnNm"], rain_mm))

        if len(rows) >= int(body["totalCount"]):
            break
        page += 1

    rows.sort(key=lambda row: row[0])
    expected = [START_DATE + timedelta(days=i) for i in range((END_DATE - START_DATE).days + 1)]
    if [row[0] for row in rows] != expected:
        raise ValueError("조회 기간에 누락되거나 중복된 날짜가 있습니다.")
    return rows


def save_excel(rows, output_file):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "서울 일강수량"
    sheet.append(("날짜", "요일", "관측소", "일강수량(mm)"))
    for row in rows:
        sheet.append(row)
        sheet.cell(sheet.max_row, 1).number_format = "yyyy-mm-dd"
        sheet.cell(sheet.max_row, 4).number_format = "0.0"
    for column, width in zip("ABCD", (16, 13, 13, 18)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A2"
    workbook.save(output_file)


def main():
    api_key = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("[오류] DATA_GO_KR_API_KEY에 공공데이터포털 Decoding 키를 설정하세요.")

    try:
        rows = fetch_rainfall(api_key)
        save_excel(rows, OUTPUT_FILE)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"[오류] {error}") from None

    print(f"저장 완료 ({len(rows)}행) {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    main()

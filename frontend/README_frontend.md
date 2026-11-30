## 화면 (Streamlit)
카페 사장님이 쓰는 화면입니다. `frontend/app.py`가 위 API 서버를 불러서 결과를 보여 줍니다. 계산은 모두 API 서버가 하고, 화면은 서버가 준 값과 문구를 그대로 보여 줍니다.
- 날짜와 평소 준비 수량을 넣으면 **적정 재고량**을 가장 크게 보여 줍니다.
- 과거 기록으로 요일별 평균 판매량을 강수 구간(비 없음 / 약한 비 / 강한 비)별 막대그래프로 보여 줍니다.

### 설치
README.md가 있는 폴더에서 실행합니다. 첫 줄은 API 서버용, 둘째 줄은 화면용 패키지입니다.
```powershell
pip install -r requirements.txt
```
```powershell
pip install -r frontend/requirements.txt
```

### 실행 순서
PowerShell 창 2개를 씁니다. **두 창 모두 README.md가 있는 폴더에서** 실행합니다.

**[창 1] API 서버**를 먼저 켭니다. 시연이 끝날 때까지 닫지 않습니다.
```powershell
python -m uvicorn main:app --reload
```

**[창 2] 화면**을 켭니다. 브라우저가 자동으로 열리고, 열리지 않으면 http://localhost:8501 을 직접 엽니다.
```powershell
python -m streamlit run frontend/app.py
```

끝낼 때는 각 창에서 `Ctrl + C`를 누릅니다.

- **인증키가 없어도 바로 실행됩니다.** 인증키가 없으면 API 서버가 샘플 예보(`data/sample/forecast_sample.csv`)로 계산합니다. 화면에는 "저장된 샘플 예보로 계산합니다" 안내가 함께 나옵니다.
- **[창 1] 서버를 켜지 않고 화면만 켜면** "API 서버를 먼저 실행하세요"와 서버 실행 명령이 나옵니다. [창 1]에서 서버를 켠 뒤 화면을 새로고침(F5)합니다.

### (선택) 같은 와이파이의 휴대폰에서 보기
[창 2]에서 아래 명령으로 화면을 켭니다.
```powershell
python -m streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501
```
창에 나오는 `Network URL: http://192.168.x.x:8501` 주소를 휴대폰 브라우저에 입력합니다. 휴대폰과 PC는 같은 와이파이에 연결되어 있어야 합니다.

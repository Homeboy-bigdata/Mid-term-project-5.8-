# FastAPI 기반 격언 관리 및 분석 시스템

`quotes.toscrape.com`에서 카테고리별 격언을 수집하고, SQLite에 저장한 뒤 FastAPI REST API와 Gradio UI로 관리하는 중간고사 과제용 프로젝트입니다.

## 주요 기능

- 카테고리별 격언 크롤링 및 SQLite 저장
- FastAPI 기반 CRUD API
- Swagger UI 제공: `/docs`
- Gradio UI 마운트: `/gradio`
- 단어 빈도수 분석
- 저자별 격언 분포 분석
- 랜덤 격언 확인 기능

## 파일 안내

- `colab_main.py`: Colab에서 가장 쉽게 실행할 수 있는 단일 파일 버전
- `main.py`: 로컬 분리형 버전
- `requirements.txt`: 필요한 패키지 목록
- `COLAB_RUN.md`: Colab 실행 가이드

## Colab 실행

Colab에는 `colab_main.py` 하나만 업로드해도 됩니다.

```python
%cd /content
!pip install fastapi uvicorn gradio httpx beautifulsoup4 pandas pyngrok
!pkill -9 -f uvicorn
!fuser -k 8000/tcp
!nohup python -m uvicorn colab_main:app --host 0.0.0.0 --port 8000 > /content/uvicorn.log 2>&1 &
!sleep 3
!cat /content/uvicorn.log
```

그 다음 ngrok으로 외부 링크를 생성합니다.

```python
from pyngrok import ngrok
ngrok.kill()
ngrok.set_auth_token("YOUR_NGROK_TOKEN")
tunnel = ngrok.connect(8000)
print(tunnel.public_url)
```

## 로컬 실행

```powershell
cd "C:\Users\halil\Documents\Codex\2026-04-17-import-gradio-as-gr-1-interface"
python -m pip install -r requirements.txt
python -m uvicorn colab_main:app --reload
```

실행 후 접속:

- 메인 화면: `http://127.0.0.1:8000/`
- Swagger 문서: `http://127.0.0.1:8000/docs`
- Gradio UI: `http://127.0.0.1:8000/gradio`

## 대표 API

- `POST /quotes/crawl?category=love&limit=20`
- `POST /quotes`
- `GET /quotes`
- `GET /quotes/{id}`
- `PUT /quotes/{id}`
- `DELETE /quotes/{id}`
- `GET /stats/summary`
- `GET /stats/word-frequency`
- `GET /stats/author-distribution`

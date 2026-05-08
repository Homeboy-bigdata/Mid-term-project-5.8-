import re
import sqlite3
from collections import Counter
from pathlib import Path

import gradio as gr
import httpx
import pandas as pd
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse
from gradio.routes import mount_gradio_app
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "quotes.db"
BASE_URL = "https://quotes.toscrape.com"

STOPWORDS = {
    "the", "and", "a", "an", "to", "of", "in", "is", "it", "for", "on",
    "that", "with", "as", "be", "are", "at", "by", "from", "your", "you",
    "i", "my", "me", "we", "our", "this", "was", "but", "or", "not",
}

CUSTOM_CSS = """
.gradio-container {
    background:
        radial-gradient(circle at top left, #fff4cc 0%, #fff4cc 12%, transparent 35%),
        radial-gradient(circle at bottom right, #d8f3dc 0%, #d8f3dc 10%, transparent 32%),
        linear-gradient(135deg, #f8f5ef 0%, #eef6ff 100%);
    font-family: 'Trebuchet MS', 'Segoe UI', sans-serif;
}

#hero-card {
    background: linear-gradient(135deg, #1f3c88 0%, #4a7c59 100%);
    border-radius: 24px;
    padding: 28px;
    color: white;
    box-shadow: 0 18px 40px rgba(31, 60, 136, 0.18);
    margin-bottom: 12px;
}

#hero-card h1 {
    font-size: 34px;
    margin-bottom: 10px;
}

#hero-card p {
    font-size: 16px;
    line-height: 1.6;
    margin: 0;
}

.section-note {
    background: rgba(255, 255, 255, 0.82);
    border: 1px solid #d6e4f0;
    border-radius: 18px;
    padding: 12px 16px;
    margin: 8px 0 16px 0;
}

.gr-button-primary {
    background: linear-gradient(135deg, #d97706 0%, #b45309 100%) !important;
    border: none !important;
}

.gr-button-secondary {
    border-radius: 12px !important;
}

.gr-tabitem {
    border-radius: 18px !important;
}
"""


class QuoteCreate(BaseModel):
    text: str = Field(..., min_length=1)
    author: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    tags: str = ""


class QuoteUpdate(BaseModel):
    text: str | None = None
    author: str | None = None
    category: str | None = None
    tags: str | None = None


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quotes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                author TEXT NOT NULL,
                category TEXT NOT NULL,
                tags TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


def row_to_dict(row):
    return {
        "id": row["id"],
        "text": row["text"],
        "author": row["author"],
        "category": row["category"],
        "tags": row["tags"],
        "created_at": row["created_at"],
    }


def fetch_quotes_by_category(category: str, limit: int = 20):
    category = category.strip().lower()
    collected = []
    page = 1

    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        while len(collected) < limit:
            response = client.get(f"{BASE_URL}/tag/{category}/page/{page}/")
            if response.status_code == 404:
                break
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")
            quotes = soup.select("div.quote")
            if not quotes:
                break

            for quote in quotes:
                text = quote.select_one("span.text")
                author = quote.select_one("small.author")
                tags = [tag.get_text(strip=True) for tag in quote.select(".tags a.tag")]
                if not text or not author:
                    continue
                collected.append(
                    {
                        "text": text.get_text(strip=True).strip("“”"),
                        "author": author.get_text(strip=True),
                        "category": category,
                        "tags": ", ".join(tags),
                    }
                )
                if len(collected) >= limit:
                    break
            page += 1

    return collected


def list_quotes_data(category=None, author=None, search=None, limit=100):
    query = "SELECT * FROM quotes WHERE 1=1"
    params = []

    if category:
        query += " AND lower(category) = lower(?)"
        params.append(category)
    if author:
        query += " AND lower(author) LIKE lower(?)"
        params.append(f"%{author}%")
    if search:
        query += " AND lower(text) LIKE lower(?)"
        params.append(f"%{search}%")

    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [row_to_dict(row) for row in rows]


def get_quote_data(quote_id: int):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM quotes WHERE id = ?", (quote_id,)).fetchone()
    return row_to_dict(row) if row else None


def create_quote_data(payload: QuoteCreate):
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO quotes (text, author, category, tags)
            VALUES (?, ?, ?, ?)
            """,
            (payload.text, payload.author, payload.category, payload.tags),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM quotes WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return row_to_dict(row)


def update_quote_data(quote_id: int, payload: QuoteUpdate):
    current = get_quote_data(quote_id)
    if not current:
        return None

    merged = {
        "text": payload.text if payload.text is not None else current["text"],
        "author": payload.author if payload.author is not None else current["author"],
        "category": payload.category if payload.category is not None else current["category"],
        "tags": payload.tags if payload.tags is not None else current["tags"],
    }

    with get_connection() as conn:
        conn.execute(
            """
            UPDATE quotes
            SET text = ?, author = ?, category = ?, tags = ?
            WHERE id = ?
            """,
            (
                merged["text"],
                merged["author"],
                merged["category"],
                merged["tags"],
                quote_id,
            ),
        )
        conn.commit()
    return get_quote_data(quote_id)


def delete_quote_data(quote_id: int):
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM quotes WHERE id = ?", (quote_id,))
        conn.commit()
    return cursor.rowcount > 0


def crawl_and_save(category: str, limit: int = 20):
    quotes = fetch_quotes_by_category(category, limit)
    inserted = 0

    with get_connection() as conn:
        for quote in quotes:
            exists = conn.execute(
                """
                SELECT id FROM quotes
                WHERE text = ? AND author = ? AND category = ?
                """,
                (quote["text"], quote["author"], quote["category"]),
            ).fetchone()
            if exists:
                continue
            conn.execute(
                """
                INSERT INTO quotes (text, author, category, tags)
                VALUES (?, ?, ?, ?)
                """,
                (quote["text"], quote["author"], quote["category"], quote["tags"]),
            )
            inserted += 1
        conn.commit()

    return {
        "category": category.lower(),
        "requested": limit,
        "fetched": len(quotes),
        "inserted": inserted,
    }


def summary_stats_data():
    with get_connection() as conn:
        total_quotes = conn.execute("SELECT COUNT(*) FROM quotes").fetchone()[0]
        total_authors = conn.execute("SELECT COUNT(DISTINCT author) FROM quotes").fetchone()[0]
        total_categories = conn.execute("SELECT COUNT(DISTINCT category) FROM quotes").fetchone()[0]
    return {
        "total_quotes": total_quotes,
        "total_authors": total_authors,
        "total_categories": total_categories,
    }


def word_frequency_data(top_n=10, category=None):
    query = "SELECT text FROM quotes"
    params = []
    if category:
        query += " WHERE lower(category) = lower(?)"
        params.append(category)

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()

    words = []
    for row in rows:
        words.extend(re.findall(r"[A-Za-z']+", row["text"].lower()))

    filtered = [word for word in words if word not in STOPWORDS and len(word) > 2]
    counts = Counter(filtered).most_common(top_n)
    return [{"word": word, "count": count} for word, count in counts]


def author_distribution_data(top_n=10):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT author, COUNT(*) AS quote_count
            FROM quotes
            GROUP BY author
            ORDER BY quote_count DESC, author ASC
            LIMIT ?
            """,
            (top_n,),
        ).fetchall()
    return [{"author": row["author"], "quote_count": row["quote_count"]} for row in rows]


def load_quotes_df(category=None, author=None, search=None, limit=100):
    rows = list_quotes_data(category=category, author=author, search=search, limit=limit)
    if not rows:
        return pd.DataFrame(columns=["id", "text", "author", "category", "tags", "created_at"])
    return pd.DataFrame(rows)


def crawl_from_ui(category, limit):
    if not category:
        return "카테고리를 입력하세요.", load_quotes_df()
    result = crawl_and_save(category, int(limit))
    summary = summary_stats_data()
    message = (
        f"카테고리: {result['category']}\n"
        f"요청 개수: {result['requested']}\n"
        f"수집 개수: {result['fetched']}\n"
        f"신규 저장 개수: {result['inserted']}\n"
        f"전체 저장 격언 수: {summary['total_quotes']}"
    )
    return message, load_quotes_df()


def create_from_ui(text, author, category, tags):
    payload = QuoteCreate(text=text, author=author, category=category, tags=tags or "")
    create_quote_data(payload)
    return "새 격언이 저장되었습니다.", load_quotes_df()


def update_from_ui(quote_id, text, author, category, tags):
    if quote_id is None:
        return "수정할 ID를 입력하세요.", load_quotes_df()
    payload = QuoteUpdate(text=text, author=author, category=category, tags=tags)
    quote = update_quote_data(int(quote_id), payload)
    if not quote:
        return "해당 ID의 격언을 찾을 수 없습니다.", load_quotes_df()
    return f"{int(quote_id)}번 격언이 수정되었습니다.", load_quotes_df()


def delete_from_ui(quote_id):
    if quote_id is None:
        return "삭제할 ID를 입력하세요.", load_quotes_df()
    deleted = delete_quote_data(int(quote_id))
    if not deleted:
        return "해당 ID의 격언을 찾을 수 없습니다.", load_quotes_df()
    return f"{int(quote_id)}번 격언이 삭제되었습니다.", load_quotes_df()


def random_quote_ui():
    rows = list_quotes_data(limit=500)
    if not rows:
        return "먼저 크롤링을 실행해 데이터를 저장하세요."
    row = pd.DataFrame(rows).sample(1).iloc[0]
    return (
        f"\"{row['text']}\"\n\n"
        f"저자: {row['author']}\n"
        f"카테고리: {row['category']}\n"
        f"태그: {row['tags']}"
    )


def analysis_for_ui(top_n, category):
    word_df = pd.DataFrame(word_frequency_data(top_n=int(top_n), category=category or None))
    author_df = pd.DataFrame(author_distribution_data())
    if word_df.empty:
        word_df = pd.DataFrame({"word": [], "count": []})
    if author_df.empty:
        author_df = pd.DataFrame({"author": [], "quote_count": []})

    summary = summary_stats_data()
    summary_md = (
        f"### 데이터 요약\n"
        f"- 전체 격언 수: {summary['total_quotes']}\n"
        f"- 저자 수: {summary['total_authors']}\n"
        f"- 카테고리 수: {summary['total_categories']}\n"
        f"- Swagger 문서: `/docs`\n"
        f"- Gradio 화면: `/gradio`"
    )
    return word_df, author_df, summary_md


init_db()

app = FastAPI(
    title="Quotes Management and Analytics API",
    description="FastAPI + Gradio integrated quote management service",
    version="1.0.0",
)


@app.get("/")
def root():
    return RedirectResponse(url="/gradio")


@app.post("/quotes/crawl")
def crawl_quotes(
    category: str = Query(..., description="quotes.toscrape.com tag name"),
    limit: int = Query(20, ge=1, le=100),
):
    try:
        return crawl_and_save(category, limit)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/quotes")
def list_quotes(
    category: str | None = None,
    author: str | None = None,
    search: str | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    return list_quotes_data(category=category, author=author, search=search, limit=limit)


@app.get("/quotes/{quote_id}")
def get_quote(quote_id: int):
    quote = get_quote_data(quote_id)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found.")
    return quote


@app.post("/quotes")
def create_quote(payload: QuoteCreate):
    return create_quote_data(payload)


@app.put("/quotes/{quote_id}")
def update_quote(quote_id: int, payload: QuoteUpdate):
    quote = update_quote_data(quote_id, payload)
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found.")
    return quote


@app.delete("/quotes/{quote_id}")
def delete_quote(quote_id: int):
    deleted = delete_quote_data(quote_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Quote not found.")
    return {"message": f"Quote {quote_id} deleted successfully."}


@app.get("/stats/summary")
def summary_stats():
    return summary_stats_data()


@app.get("/stats/word-frequency")
def word_frequency(
    top_n: int = Query(10, ge=1, le=30),
    category: str | None = None,
):
    return word_frequency_data(top_n=top_n, category=category)


@app.get("/stats/author-distribution")
def author_distribution(top_n: int = Query(10, ge=1, le=30)):
    return author_distribution_data(top_n=top_n)


with gr.Blocks(
    title="격언 관리 및 분석 시스템",
    theme=gr.themes.Soft(
        primary_hue="amber",
        secondary_hue="blue",
        neutral_hue="slate",
    ),
    css=CUSTOM_CSS,
) as gradio_app:
    gr.HTML(
        """
        <div id="hero-card">
            <h1>격언 관리 및 분석 시스템</h1>
            <p>
                quotes.toscrape.com 에서 카테고리별 격언을 수집하고,
                SQLite에 저장한 뒤 FastAPI와 Gradio로 조회, CRUD, 분석까지 수행하는 통합 서비스입니다.
            </p>
        </div>
        """
    )

    with gr.Tab("크롤링"):
        gr.HTML("<div class='section-note'>카테고리를 입력하면 해당 태그의 격언을 수집하고 중복 없이 저장합니다.</div>")
        with gr.Row():
            crawl_category = gr.Textbox(label="카테고리", placeholder="예: love, life, humor")
            crawl_limit = gr.Slider(label="수집 개수", minimum=1, maximum=50, step=1, value=20)
        crawl_button = gr.Button("크롤링 후 저장", variant="primary")
        crawl_result = gr.Textbox(label="크롤링 결과", lines=6)
        crawl_table = gr.Dataframe(label="저장된 격언", wrap=True)
        crawl_button.click(crawl_from_ui, inputs=[crawl_category, crawl_limit], outputs=[crawl_result, crawl_table])

    with gr.Tab("조회"):
        gr.HTML("<div class='section-note'>카테고리, 저자, 문장 키워드로 저장된 격언을 빠르게 검색할 수 있습니다.</div>")
        with gr.Row():
            filter_category = gr.Textbox(label="카테고리 필터")
            filter_author = gr.Textbox(label="저자 필터")
            filter_search = gr.Textbox(label="문장 검색")
        refresh_button = gr.Button("조회", variant="primary")
        quotes_table = gr.Dataframe(label="격언 목록", wrap=True)
        refresh_button.click(
            load_quotes_df,
            inputs=[filter_category, filter_author, filter_search],
            outputs=[quotes_table],
        )

    with gr.Tab("CRUD"):
        gr.HTML("<div class='section-note'>직접 격언을 추가하고, 기존 데이터를 ID 기준으로 수정하거나 삭제할 수 있습니다.</div>")
        with gr.Row():
            create_text = gr.Textbox(label="격언", lines=3)
            create_author = gr.Textbox(label="저자")
        with gr.Row():
            create_category = gr.Textbox(label="카테고리")
            create_tags = gr.Textbox(label="태그")
        create_button = gr.Button("격언 추가", variant="primary")
        crud_status = gr.Textbox(label="처리 결과")

        gr.Markdown("### 수정 / 삭제")
        edit_id = gr.Number(label="대상 ID", precision=0)
        with gr.Row():
            edit_text = gr.Textbox(label="새 격언", lines=3)
            edit_author = gr.Textbox(label="새 저자")
        with gr.Row():
            edit_category = gr.Textbox(label="새 카테고리")
            edit_tags = gr.Textbox(label="새 태그")
        with gr.Row():
            update_button = gr.Button("격언 수정")
            delete_button = gr.Button("격언 삭제", variant="stop")
        crud_table = gr.Dataframe(label="현재 데이터", wrap=True)

        create_button.click(
            create_from_ui,
            inputs=[create_text, create_author, create_category, create_tags],
            outputs=[crud_status, crud_table],
        )
        update_button.click(
            update_from_ui,
            inputs=[edit_id, edit_text, edit_author, edit_category, edit_tags],
            outputs=[crud_status, crud_table],
        )
        delete_button.click(delete_from_ui, inputs=[edit_id], outputs=[crud_status, crud_table])

    with gr.Tab("추가 기능"):
        gr.HTML("<div class='section-note'>저장된 격언 중 하나를 랜덤으로 뽑아 빠르게 확인할 수 있습니다.</div>")
        random_box = gr.Textbox(label="랜덤 격언", lines=8)
        random_button = gr.Button("랜덤 격언 보기")
        random_button.click(random_quote_ui, outputs=[random_box])

    with gr.Tab("분석"):
        gr.HTML("<div class='section-note'>단어 빈도와 저자별 분포를 시각화하여 데이터 특징을 분석합니다.</div>")
        with gr.Row():
            stats_top_n = gr.Slider(label="상위 단어 개수", minimum=5, maximum=20, step=1, value=10)
            stats_category = gr.Textbox(label="카테고리 필터 (선택)")
        stats_button = gr.Button("분석 실행", variant="primary")
        word_chart = gr.BarPlot(x="word", y="count", title="단어 빈도수")
        author_chart = gr.BarPlot(x="author", y="quote_count", title="저자별 격언 수")
        summary_md = gr.Markdown("### 데이터 요약")
        stats_button.click(
            analysis_for_ui,
            inputs=[stats_top_n, stats_category],
            outputs=[word_chart, author_chart, summary_md],
        )


app = mount_gradio_app(app, gradio_app, path="/gradio")

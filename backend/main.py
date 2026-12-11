import json
import time
from decimal import Decimal
from pathlib import Path

import psycopg2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ai_service import generate_answer, translate_text_to_sql
from db import execute_query

app = FastAPI(title="Bản đồ Thông minh Hà Nội")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
FRONTEND_FILE = FRONTEND_DIR / "index.html"

app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


class AskRequest(BaseModel):
    question: str


def _serialize_value(val):
    if isinstance(val, Decimal):
        return float(val)
    return val


def _is_geom_key(key: str) -> bool:
    k = key.lower()
    return "geojson" in k or k in ("geom", "the_geom", "centroid_geom", "st_asgeojson")


def _is_hidden_id_key(key: str) -> bool:
    k = key.lower()
    return k == "id" or k.endswith("_id") or k in ("code", "ma_dinh_danh")


def _extract_table_and_geojson(rows: list[dict]):
    table_rows = []
    features = []

    for idx, row in enumerate(rows):
        props = {}
        geom_obj = None

        for key, value in row.items():
            # Tách toàn bộ cột hình học/GeoJSON (kể cả hospital_geojson, landuse_geojson...)
            if _is_geom_key(key):
                if geom_obj is None and value:
                    try:
                        parsed = json.loads(value) if isinstance(value, str) else value
                        if isinstance(parsed, dict) and "type" in parsed:
                            geom_obj = parsed
                    except json.JSONDecodeError:
                        pass
                continue

            # Lọc bỏ hoàn toàn các cột ID kỹ thuật khỏi dữ liệu trả về và AI
            if _is_hidden_id_key(key):
                continue

            props[key] = _serialize_value(value)

        table_rows.append(props)
        if geom_obj:
            feature_props = dict(props)
            feature_props["_row_index"] = idx
            features.append(
                {
                    "type": "Feature",
                    "geometry": geom_obj,
                    "properties": feature_props,
                }
            )

    geojson = {"type": "FeatureCollection", "features": features}
    return table_rows, geojson


@app.get("/")
def serve_frontend():
    return FileResponse(FRONTEND_FILE)


@app.post("/api/ask")
def ask_map(req: AskRequest):
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Vui lòng nhập câu hỏi của bạn.")

    t0 = time.perf_counter()

    try:
        sql, is_route = translate_text_to_sql(question)
        print(f"\n--- [SQL] {question} ---\n{sql}\n")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Không thể kết nối trợ lý AI lúc này: {e}")
    t1 = time.perf_counter()

    try:
        raw_rows = execute_query(sql)
    except psycopg2.errors.QueryCanceled as e:
        print(f"[TIMEOUT] {e}")
        return {
            "status": "sql_error",
            "error": "Câu hỏi này cần quét lượng dữ liệu bản đồ quá lớn nên bị quá thời gian xử lý. Bạn thử thu hẹp phạm vi hoặc hỏi cụ thể hơn nhé.",
            "answer": None,
            "is_route": False,
            "row_count": 0,
            "geojson": {"type": "FeatureCollection", "features": []},
        }
    except psycopg2.OperationalError as e:
        if "timeout" in str(e).lower():
            return {
                "status": "sql_error",
                "error": "Câu hỏi này cần xử lý lượng dữ liệu quá lớn nên bị quá thời gian chờ. Bạn thử hỏi cụ thể hơn nhé.",
                "answer": None,
                "is_route": False,
                "row_count": 0,
                "geojson": {"type": "FeatureCollection", "features": []},
            }
        raise HTTPException(status_code=500, detail="Không thể kết nối tới dữ liệu bản đồ lúc này.")
    except (psycopg2.Error, ValueError) as e:
        print(f"[SQL_ERROR] {e}")
        return {
            "status": "sql_error",
            "error": "Mình chưa xử lý được câu hỏi này. Bạn thử diễn đạt rõ tên địa điểm hơn nhé.",
            "answer": None,
            "is_route": False,
            "row_count": 0,
            "geojson": {"type": "FeatureCollection", "features": []},
        }
    t2 = time.perf_counter()

    table_rows, geojson = _extract_table_and_geojson(raw_rows)
    if not is_route:
        is_route = any("path_seq" in r for r in table_rows)

    try:
        answer = generate_answer(question, table_rows, is_route)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tổng hợp câu trả lời: {e}")
    t3 = time.perf_counter()

    print(
        f"[ASK] '{question}' -> {len(table_rows)} rows | "
        f"ai_1={round((t1-t0)*1000)}ms | db={round((t2-t1)*1000)}ms | ai_2={round((t3-t2)*1000)}ms"
    )

    return {
        "status": "ok",
        "answer": answer,
        "is_route": is_route,
        "row_count": len(table_rows),
        "geojson": geojson,
    }
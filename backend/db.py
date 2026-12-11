import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "hanoi_osm"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        options="-c statement_timeout=25000",
    )


def execute_query(sql: str):
    cleaned = sql.strip().lstrip("(").upper()
    if not (cleaned.startswith("SELECT") or cleaned.startswith("WITH")):
        raise ValueError("Chỉ cho phép thực thi câu lệnh đọc (SELECT hoặc WITH).")

    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql)
            rows = cur.fetchall()
            return [dict(r) for r in rows]
    finally:
        conn.close()


if __name__ == "__main__":
    test_sql = """
        SELECT id, name, ST_AsGeoJSON(geom) AS geojson
        FROM adm_tinh
        LIMIT 1;
    """
    result = execute_query(test_sql)
    print("Kết nối thành công! Số dòng trả về:", len(result))
    if result:
        print("Tên khu vực:", result[0]["name"])
        print("Độ dài chuỗi GeoJSON:", len(result[0]["geojson"]))
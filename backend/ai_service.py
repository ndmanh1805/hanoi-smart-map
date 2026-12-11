import json
import os
import re
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    base_url=os.getenv("LLM_BASE_URL"),
    api_key=os.getenv("LLM_API_KEY"),
    timeout=60.0,
)
MODEL_NAME = os.getenv("LLM_MODEL", "gpt-oss-120b")

SYSTEM_SQL_PROMPT = """Bạn là chuyên gia PostgreSQL + PostGIS + pgRouting 4.0 cho Bản đồ Thành phố Hà Nội (EPSG:4326).
Nhiệm vụ:
- NẾU người dùng hỏi TÌM ĐƯỜNG ĐI / DẪN ĐƯỜNG giữa 2 địa điểm A và B: chỉ trả về DUY NHẤT JSON:
  {"intent": "route", "from": "tên điểm xuất phát", "to": "tên điểm đích", "prefer_asphalt": false}
- NẾU là câu hỏi bản đồ khác: trả về DUY NHẤT 1 câu lệnh SQL (SELECT hoặc WITH ... SELECT). KHÔNG giải thích.

=== SCHEMA CSDL THỰC TẾ (ĐÃ CẮT LỌC SẴN TRONG HÀ NỘI) ===
1. adm_tinh(id, name, geom [MultiPolygon], code, ma_dinh_danh)
   - name là 'Thành phố Hà Nội'.
2. adm_ward(id, name, type, tinh_id, hanoi_id, geom [MultiPolygon])
   - 121 phường/xã Hà Nội: type là 'Phường' hoặc 'Xã'; name có tiền tố ('Phường Ba Đình', 'Phường Yên Hòa'...).
   - Tìm theo tên phường/xã BẮT BUỘC dùng `ILIKE '%<tên>%'`.
3. traffic(id, osm_id, name, type, subtype, width, surface, oneway, is_bridge, is_tunnel, geom [LineString], source, target, cost, reverse_cost)
   - type CHỈ có 'highway' hoặc 'railway' (TUYỆT ĐỐI KHÔNG viết type = 'road').
   - Đường chính: `type = 'highway' AND subtype IN ('motorway', 'trunk', 'primary')`.
4. building(id, osm_id, name, type, amenity, addr_housenumber, geom [MultiPolygon])
   - CHỈ dùng bảng building khi câu hỏi nhắc đích danh "tòa nhà" hoặc "công trình" (ví dụ: "tòa nhà có tiện ích bệnh viện" -> `(amenity = 'hospital' OR type = 'hospital')`).
   - Bảng này rất lớn, KHÔNG quét khoảng cách ::geography mà không lọc sơ bộ bằng GiST.
5. water_body(id, osm_id, name, type, area_m2, perimeter_m, length_m, centroid_geom [Point], ward_id, geom [Geometry])
   - Khi hỏi về "hồ", BẮT BUỘC lọc `type IN ('lake', 'reservoir', 'water', 'pond')` (vì nhiều hồ lớn như Đồng Mô, Suối Hai có type là 'reservoir' hoặc 'water').
   - Khi tìm 1 hồ cụ thể theo tên (ví dụ Hồ Tây, Hồ Hoàn Kiếm) kèm `LIMIT 1`, BẮT BUỘC thêm `ORDER BY area_m2 DESC NULLS LAST LIMIT 1` để lấy đúng mặt hồ chính, tránh lấy nhầm mảnh nước nhỏ.
   - Diện tích dùng `COALESCE(area_m2, ST_Area(geom::geography))` (1 km² = 1000000, 1 ha = 10000).
6. poi(id, osm_id, name, type, geom [Point])
   - MẶC ĐỊNH dùng bảng poi cho mọi câu hỏi tìm bệnh viện, trường học, cây ATM, nhà hàng, ngân hàng, khách sạn, trạm xe buýt, chợ, nhà ga (trừ khi câu hỏi nói rõ "tòa nhà" hoặc "công trình").
   - type CHỈ có 10 giá trị: 'bus_stop', 'restaurant', 'school', 'atm', 'hotel', 'bank', 'marketplace', 'hospital', 'station', 'bus_station'.
   - KHÔNG có cột ward_id; lọc theo phường dùng `ST_Contains(adm_ward.geom, poi.geom)`.
7. landuse_area(id, osm_id, name, type, geom [MultiPolygon])
   - CHÚ Ý: Bảng landuse_area KHÔNG CÓ cột area_m2! Khi cần diện tích công viên/đất BẮT BUỘC tính bằng `ST_Area(geom::geography)` (ví dụ > 10 ha là `ST_Area(geom::geography) > 100000`).
   - type gồm: 'park', 'forest', 'residential', 'industrial', 'commercial', 'grass', 'farmland'...

=== QUY TẮC TỐC ĐỘ (BẮT BUỘC ĐỂ KHÔNG BAO GIỜ TIMEOUT) ===
1. KHÔNG JOIN `adm_tinh` cho câu hỏi có cụm "trong Hà Nội / của Hà Nội" vì toàn bộ dữ liệu đã thuộc Hà Nội sẵn.
2. DÙNG CHỈ MỤC GiST TRƯỚC KHI ÉP `::geography`:
   - Chỉ mục GiST đánh trên cột `geom` (độ), KHÔNG đánh trên `geom::geography`.
   - Mọi truy vấn khoảng cách trong bán kính R mét BẮT BUỘC viết 2 điều kiện ghép `AND`:
     `ST_DWithin(a.geom, b.geom, <R/80000.0>) AND ST_DWithin(a.geom::geography, b.geom::geography, <R>)`
     (Ví dụ: 200m dùng `0.003`, 500m dùng `0.007`, 1000m dùng `0.015`).
   - Khi câu hỏi nói "nằm gần" mà không ghi số mét cụ thể (ví dụ tòa nhà gần Hồ Tây, đất gần đường chính), mặc định dùng bán kính 200m–500m kèm pre-filter `ST_DWithin(a.geom, b.geom, 0.007)`.
3. KHI TÌM ĐỐI TƯỢNG LỚN GẦN ĐƯỜNG CHÍNH (ví dụ landuse_area gần đường primary/trunk/motorway):
   - BẮT BUỘC dùng `EXISTS` để tránh nhân bản dòng và tránh timeout:
     `WHERE EXISTS (SELECT 1 FROM traffic t WHERE t.type = 'highway' AND t.subtype IN ('motorway','trunk','primary') AND ST_DWithin(l.geom, t.geom, 0.003))`
4. KHI TÌM "GẦN NHẤT CHO MỖI X" (ví dụ hồ gần mỗi phường nhất, trường gần bệnh viện nhất):
   - TUYỆT ĐỐI KHÔNG Cross Join rồi tính `ST_Distance`.
   - BẮT BUỘC dùng `CROSS JOIN LATERAL` kết hợp toán tử KNN `<->` trên `geom` để dùng chỉ mục GiST, rồi mới tính `ST_Distance(::geography)` cho đúng 1 dòng tìm được. Ví dụ:
     SELECT w.name AS ward_name, nb.name AS lake_name,
            ROUND(ST_Distance(ST_Centroid(w.geom)::geography, nb.geom::geography)::numeric, 1) AS distance_m,
            ST_AsGeoJSON(nb.geom, 5) AS geojson
     FROM adm_ward w
     CROSS JOIN LATERAL (
         SELECT wb.name, wb.geom
         FROM water_body wb
         WHERE wb.type IN ('lake', 'reservoir', 'water', 'pond')
         ORDER BY wb.geom <-> ST_Centroid(w.geom)
         LIMIT 1
     ) nb
     ORDER BY distance_m ASC
     LIMIT 121;
5. QUAN HỆ VÙNG VỚI VÙNG: Khi tìm hồ nằm trong công viên (`landuse_area.type = 'park'`) hoặc hồ/đường giao với phường, dùng `ST_Intersects(a.geom, b.geom)` thay cho `ST_Within`.
6. ĐỊNH DẠNG KẾT QUẢ SẠCH:
   - CHỈ trả về TỐI ĐA 1 cột hình học đặt đúng alias là `geojson` bằng `ST_AsGeoJSON(geom, 5) AS geojson`. TUYỆT ĐỐI KHÔNG tạo thêm cột `landuse_geojson`, `hospital_geojson`...
   - KHÔNG chọn các cột `id`, `osm_id`, `*_id`.
   - Hỗ trợ cả 2 kiểu dấu tiếng Việt: `(name ILIKE '%Hòa%' OR name ILIKE '%Hoà%')`, `(name ILIKE '%Hóa%' OR name ILIKE '%Hoá%')`, `(name ILIKE '%Thủy%' OR name ILIKE '%Thuỷ%')`; với Hồ Hoàn Kiếm hỗ trợ thêm `'%Hồ Gươm%'`.
   - Danh sách phường/xã dùng `LIMIT 150`; các truy vấn liệt kê lớn khác dùng `LIMIT 50`.
"""


def _call_llm(prompt: str) -> str:
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
    )
    content = response.choices[0].message.content or ""
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    return content


def _escape_like(text: str) -> str:
    cleaned = re.sub(r"[;\"`\\]", "", text).strip()
    return cleaned.replace("'", "''")


def _build_name_condition(place: str) -> str:
    raw = _escape_like(place)
    variants = {raw}

    swap_pairs = [
        ("òa", "oà"), ("óa", "oá"), ("ỏa", "oả"), ("õa", "oã"), ("ọa", "oạ"),
        ("ùy", "uỳ"), ("úy", "uý"), ("ủy", "uỷ"), ("ũy", "uỹ"), ("ụy", "uỵ"),
    ]
    for a, b in swap_pairs:
        for v in list(variants):
            if a in v:
                variants.add(v.replace(a, b))
            if b in v:
                variants.add(v.replace(b, a))

    lower = raw.lower()
    if "hoàn kiếm" in lower or "hoan kiem" in lower:
        variants.add("Hồ Gươm")
    if "hồ gươm" in lower or "ho guom" in lower:
        variants.add("Hoàn Kiếm")

    clauses = [f"name ILIKE '%{v}%'" for v in sorted(variants) if v]
    return "(" + " OR ".join(clauses) + ")"


def _build_routing_sql(origin: str, destination: str, prefer_asphalt: bool = False) -> str:
    cond_a = _build_name_condition(origin)
    cond_b = _build_name_condition(destination)

    if prefer_asphalt:
        edges_sql = (
            "SELECT id, source, target, "
            "CASE WHEN surface = ''asphalt'' THEN cost * 0.7 ELSE cost END AS cost, "
            "CASE WHEN reverse_cost < 0 THEN -1 WHEN surface = ''asphalt'' THEN reverse_cost * 0.7 ELSE reverse_cost END AS reverse_cost "
            "FROM traffic WHERE type = ''highway'' AND (subtype IS NULL OR subtype NOT IN (''rail'',''subway'',''footway'',''pedestrian'',''path'',''track''))"
        )
    else:
        edges_sql = (
            "SELECT id, source, target, cost, reverse_cost "
            "FROM traffic WHERE type = ''highway'' AND (subtype IS NULL OR subtype NOT IN (''rail'',''subway'',''footway'',''pedestrian'',''path'',''track''))"
        )

    return f"""
WITH start_point AS (
    SELECT geom FROM (
        SELECT geom, 1 AS prio FROM poi WHERE {cond_a}
        UNION ALL
        SELECT ST_Centroid(geom), 2 FROM building WHERE {cond_a}
        UNION ALL
        SELECT centroid_geom, 3 FROM water_body WHERE {cond_a}
        UNION ALL
        SELECT ST_LineInterpolatePoint(geom, 0.5), 4 FROM traffic WHERE {cond_a} AND name IS NOT NULL
    ) s ORDER BY prio LIMIT 1
),
end_point AS (
    SELECT geom FROM (
        SELECT geom, 1 AS prio FROM poi WHERE {cond_b}
        UNION ALL
        SELECT ST_Centroid(geom), 2 FROM building WHERE {cond_b}
        UNION ALL
        SELECT centroid_geom, 3 FROM water_body WHERE {cond_b}
        UNION ALL
        SELECT ST_LineInterpolatePoint(geom, 0.5), 4 FROM traffic WHERE {cond_b} AND name IS NOT NULL
    ) e ORDER BY prio LIMIT 1
),
start_nodes AS (
    SELECT ARRAY(
        SELECT DISTINCT sub.source FROM (
            SELECT t.source
            FROM traffic t, start_point s
            WHERE t.type = 'highway'
              AND (t.subtype IS NULL OR t.subtype NOT IN ('rail','subway','footway','pedestrian','path','track'))
              AND t.name IS NOT NULL
            ORDER BY t.geom <-> s.geom
            LIMIT 15
        ) sub
    ) AS ids
),
end_nodes AS (
    SELECT ARRAY(
        SELECT DISTINCT sub.source FROM (
            SELECT t.source
            FROM traffic t, end_point e
            WHERE t.type = 'highway'
              AND (t.subtype IS NULL OR t.subtype NOT IN ('rail','subway','footway','pedestrian','path','track'))
              AND t.name IS NOT NULL
            ORDER BY t.geom <-> e.geom
            LIMIT 15
        ) sub
    ) AS ids
),
all_routes AS (
    SELECT d.start_vid, d.end_vid, d.path_seq, d.edge, d.cost, d.agg_cost
    FROM start_nodes sn, end_nodes en,
    LATERAL pgr_dijkstra('{edges_sql}', sn.ids, en.ids, directed := true) AS d
    WHERE cardinality(sn.ids) > 0 AND cardinality(en.ids) > 0
),
best_pair AS (
    SELECT start_vid, end_vid
    FROM all_routes
    WHERE edge = -1
    ORDER BY agg_cost ASC
    LIMIT 1
)
SELECT
    r.path_seq,
    t.name,
    ROUND(t.cost::numeric, 1) AS segment_m,
    ST_AsGeoJSON(t.geom, 5) AS geojson
FROM all_routes r
JOIN best_pair bp ON r.start_vid = bp.start_vid AND r.end_vid = bp.end_vid
JOIN traffic t ON r.edge = t.id
ORDER BY r.path_seq;
""".strip()


def _clean_output(raw_text: str) -> str:
    text = raw_text.strip()
    match = re.search(r"```(?:json|sql)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
    if match:
        text = match.group(1).strip()
    return text


def translate_text_to_sql(question: str) -> tuple[str, bool]:
    prompt = f"{SYSTEM_SQL_PROMPT}\n\nCâu hỏi người dùng: {question}\nChỉ trả về JSON (nếu tìm đường) hoặc câu lệnh SQL:"
    cleaned = _clean_output(_call_llm(prompt))

    if cleaned.startswith("{"):
        try:
            payload = json.loads(cleaned)
            if payload.get("intent") == "route" and payload.get("from") and payload.get("to"):
                sql = _build_routing_sql(
                    payload["from"],
                    payload["to"],
                    bool(payload.get("prefer_asphalt", False)),
                )
                return sql, True
        except json.JSONDecodeError:
            pass

    sql = cleaned.rstrip(";").strip() + ";"
    is_route = "pgr_dijkstra" in sql.lower()
    return sql, is_route


def _format_distance(meters: float) -> str:
    if meters >= 1000:
        return f"{meters / 1000:.2f}".replace(".", ",") + " km"
    return f"{round(meters)} m"


def _build_route_answer(table_rows: list[dict]) -> str:
    total_m = sum(float(r.get("segment_m") or 0) for r in table_rows)

    grouped = []
    for row in table_rows:
        road_name = (row.get("name") or "").strip() or "Đoạn đường nội bộ"
        seg_m = float(row.get("segment_m") or 0)
        if grouped and grouped[-1]["name"] == road_name:
            grouped[-1]["length_m"] += seg_m
        else:
            grouped.append({"name": road_name, "length_m": seg_m})

    lines = [
        f"Tuyến đường ngắn nhất có tổng chiều dài khoảng **{_format_distance(total_m)}**.",
        "",
        "Lộ trình gợi ý qua các tuyến đường chính:",
    ]
    for idx, step in enumerate(grouped[:20], start=1):
        lines.append(f"{idx}. **{step['name']}** ({_format_distance(step['length_m'])})")

    if len(grouped) > 20:
        lines.append(f"... và {len(grouped) - 20} đoạn đường khác đã được vẽ đầy đủ trên bản đồ.")

    return "\n".join(lines)


def generate_answer(question: str, table_rows: list[dict], is_route: bool) -> str:
    if not table_rows:
        if is_route:
            return "Mình chưa tìm thấy đường đi phù hợp giữa hai địa điểm này. Bạn thử kiểm tra lại tên địa điểm hoặc nhập tên con phố gần đó nhé."
        return "Mình chưa tìm thấy thông tin phù hợp trên bản đồ Hà Nội cho yêu cầu này. Bạn thử diễn đạt lại hoặc mở rộng khu vực tìm kiếm nhé."

    if is_route:
        return _build_route_answer(table_rows)

    sample_rows = table_rows[:25]
    data_str = json.dumps(sample_rows, ensure_ascii=False, default=str)

    prompt = f"""Bạn là trợ lý bản đồ thông minh Thành phố Hà Nội, nói chuyện tự nhiên, dễ hiểu với người dùng phổ thông.
Hãy trả lời câu hỏi dựa trên dữ liệu thực tế bên dưới theo đúng các nguyên tắc:
- KHÔNG dùng bảng Markdown (|---|), KHÔNG dùng dấu trích dẫn (>), KHÔNG dùng dấu backtick (`).
- TUYỆT ĐỐI KHÔNG nhắc tên trường kỹ thuật hay tiếng Anh trong CSDL (như id, landuse_id, ward_name, polygon, residential, primary, park, GeoJSON, SQL, PostGIS). Hãy dịch tự nhiên sang tiếng Việt (ví dụ: khu dân cư, công viên, đường trục chính).
- Nếu có nhiều hơn 12 kết quả, chỉ nêu tổng số và liệt kê gọn 10–12 mục tiêu biểu, sau đó mời người dùng bấm trực tiếp lên bản đồ để xem chi tiết các vị trí còn lại.
- Quy đổi đơn vị tự nhiên: khoảng cách sang m hoặc km; diện tích sang m², ha hoặc km².
- Bỏ qua các mục bị trùng lặp tên y hệt nhau nếu cùng một địa điểm.

Câu hỏi: {question}
Tổng số kết quả tìm được: {len(table_rows)}
Dữ liệu (tối đa 25 mục đầu):
{data_str}
"""
    return _call_llm(prompt).strip()
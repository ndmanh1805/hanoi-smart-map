# Hệ thống Bản đồ Thông minh Hà Nội

Ứng dụng WebGIS hỏi đáp địa lý và dẫn đường tại Hà Nội dùng FastAPI, PostGIS/pgRouting và LLM.

## Cách cài đặt và chạy
1. Restore CSDL `hanoi_osm` trên PostgreSQL (đã bật PostGIS + pgRouting).
2. Copy `backend/.env.example` thành `backend/.env`, sau đó điền mật khẩu PostgreSQL và `LLM_API_KEY`.
3. Chạy lệnh trong Terminal:
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```
4. Mở trình duyệt tại: `http://127.0.0.1:8000`
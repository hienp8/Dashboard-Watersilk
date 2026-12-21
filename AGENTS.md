# AGENTS.md — Quy tắc dành cho OpenCode Worker (Dashboard-Watersilk)

Dự án này là **Dashboard-Watersilk** chạy 100% cục bộ trên Windows, hiển thị số liệu kinh doanh Tissue Watersilk, Cuộn lớn (Jumbo roll) và Gỗ dán.

## Quy tắc làm việc bắt buộc
1. **Chế độ dữ liệu cục bộ:** KHÔNG đẩy dữ liệu thô (`inbox/`, `data/*.json`) lên GitHub; mọi thao tác đọc báo cáo và cập nhật JSON chạy tại chỗ bằng:
   ```powershell
   C:\Users\Windows\.gemini\antigravity\scratch\personal-ai-assistant\.venv\Scripts\python.exe scripts\local_ingest.py --json
   ```
2. **Bảo toàn giao diện chỉ xem (`index.html`):**
   - `index.html` phải giữ nguyên tính chất read-only (không thêm nút upload, chỉnh sửa hoặc xóa từ phía web công khai).
   - Luôn thoát XSS bằng hàm `esc(...)` khi đưa dữ liệu tên khách hàng/báo cáo vào DOM.
   - Sau khi sửa `index.html`, bắt buộc kiểm tra cú pháp JS bằng `node --check`.
3. **Bảo toàn lịch sử xử lý:** Khi sửa `scripts/ingest_reports.py` hoặc `scripts/ingest.py`, phải test với file mẫu trước và đảm bảo không làm mất dữ liệu các tháng đã chốt trong `data/data.json`, `data/weekly.json`, `data/ctt.json`, `data/daily.json`, `data/market.json`.
4. **Ngôn ngữ:** Tiếng Việt, súc tích, giữ nguyên thuật ngữ ngành giấy (Cuộn lớn/CLXK, Thành phẩm, Gỗ dán, NPP, CTT, CTBH).

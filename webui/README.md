# Scholarly Atelier - Web UI Demo

Đây là giao diện Web cao cấp (Premium Dashboard) dành cho **Academic Task Learning Agent**. Giao diện được thiết kế theo phong cách "Scholarly Atelier" tối giản, chuyên nghiệp và trực quan.

## Tính năng
- **Theo dõi tiến trình:** Hiển thị trạng thái của từng Agent (Planner, Researcher, Writer, Reviewer) theo thời gian thực.
- **Bản thảo kỹ thuật số:** Hiển thị bài viết học thuật ngay trên giao diện với định dạng Markdown chuẩn.
- **Chỉ số chất lượng:** Biểu đồ điểm số (0-100) và nhận xét từ Reviewer Agent.

## Yêu cầu
Trước khi chạy, hãy đảm bảo bạn đã cài đặt các thư viện cần thiết trong môi trường ảo:
```bash
./venv/bin/pip install fastapi uvicorn jinja2 markdown
```

## Cách chạy Demo

1. **Cấu hình môi trường:** Đảm bảo file `.env` ở thư mục gốc đã có đầy đủ `OPENAI_API_KEY` và `TAVILY_API_KEY`.
2. **Khởi chạy Server:**
   Từ thư mục gốc của dự án, chạy lệnh:
   ```bash
   python3 webui/app.py
   ```
   *(Hoặc dùng `./venv/bin/python webui/app.py` nếu bạn dùng môi trường ảo)*

3. **Truy cập:**
   Mở trình duyệt và truy cập địa chỉ:
   **[http://localhost:8000](http://localhost:8000)**

## Cấu trúc thư mục `webui/`
- `app.py`: Backend FastAPI xử lý logic và stream dữ liệu từ LangGraph.
- `index.html`: Frontend sử dụng Tailwind CSS và JavaScript (SSE) để cập nhật giao diện.

#!/bin/bash
# run.sh - Khởi động FastAPI + Streamlit cùng lúc
# Cách dùng: bash run.sh

set -e

# Màu sắc cho output
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'

echo -e "${BLUE}══════════════════════════════════════════════${NC}"
echo -e "${BLUE}   🎓 Academic Task Learning Agent - Start   ${NC}"
echo -e "${BLUE}══════════════════════════════════════════════${NC}"

# Kiểm tra .env
if [ ! -f ".env" ]; then
    echo -e "${RED}❌ File .env không tồn tại!${NC}"
    echo -e "${YELLOW}   Chạy: cp .env.example .env  rồi điền API keys${NC}"
    exit 1
fi

# Kiểm tra packages
echo -e "${YELLOW}📦 Kiểm tra dependencies...${NC}"
python -c "import fastapi, streamlit, langgraph" 2>/dev/null || {
    echo -e "${YELLOW}⚙️  Cài đặt dependencies...${NC}"
    pip install -r requirements.txt -q
}

echo -e "${GREEN}✅ Dependencies OK${NC}"

# Tạo thư mục outputs nếu chưa có
mkdir -p outputs

# Khởi động FastAPI (background)
echo -e "\n${BLUE}🚀 Khởi động FastAPI server (port 8000)...${NC}"
python -m uvicorn api.server:app --host 0.0.0.0 --port 8000 --reload &
FASTAPI_PID=$!
echo -e "${GREEN}   FastAPI PID: $FASTAPI_PID${NC}"

# Chờ FastAPI khởi động
sleep 2

# Kiểm tra FastAPI
if curl -s http://localhost:8000/api/health > /dev/null 2>&1; then
    echo -e "${GREEN}   ✅ FastAPI đang chạy: http://localhost:8000${NC}"
    echo -e "${GREEN}   📖 Swagger UI:        http://localhost:8000/docs${NC}"
else
    echo -e "${YELLOW}   ⚠️  FastAPI đang khởi động...${NC}"
fi

# Khởi động Streamlit (foreground)
echo -e "\n${BLUE}🎨 Khởi động Streamlit (port 8501)...${NC}"
echo -e "${GREEN}   🌐 Giao diện:  http://localhost:8501${NC}"
echo -e "\n${YELLOW}   Nhấn Ctrl+C để dừng cả hai server${NC}\n"

# Cleanup khi exit
trap "echo -e '\n${RED}🛑 Đang dừng servers...${NC}'; kill $FASTAPI_PID 2>/dev/null; exit" INT TERM

streamlit run app.py --server.port 8501 --server.headless false

# Dừng FastAPI khi Streamlit thoát
kill $FASTAPI_PID 2>/dev/null
echo -e "${GREEN}✅ Đã dừng tất cả servers.${NC}"

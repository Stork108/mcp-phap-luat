# Máy chủ MCP pháp luật cho Google Cloud Run.
# Kho dữ liệu được đóng gói sẵn vào image (chỉ đọc). Trước khi build, chạy trên máy:
#   phapluat dong-goi dong-goi/phapluat.db
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PHAPLUAT_DB=/app/kho/phapluat.db \
    PHAPLUAT_CHI_DOC=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install . && useradd --system --uid 10001 phapluat

COPY dong-goi/phapluat.db /app/kho/phapluat.db
RUN chmod 0444 /app/kho/phapluat.db

USER phapluat
# Cloud Run đặt biến PORT; lệnh serve tự đọc biến này.
CMD ["phapluat", "serve", "--http"]

FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py ai.py reactions.py storage.py health.py start.sh ./
RUN chmod +x start.sh

EXPOSE 8080

CMD ["bash", "start.sh"]

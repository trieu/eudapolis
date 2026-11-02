FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN groupadd --system --gid 10001 eudapolis \
    && useradd --uid 10001 --gid eudapolis --home-dir /app --shell /usr/sbin/nologin --no-create-home eudapolis \
    && mkdir -p /app/logs \
    && chown 10001:10001 /app/logs

COPY --chown=10001:10001 backend/ backend/
COPY --chown=10001:10001 data/ data/
COPY --chown=10001:10001 media/ media/
COPY --chown=10001:10001 public/ public/

USER 10001:10001

EXPOSE 3000

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "3000"]

FROM mongo:8.0 AS mongosh
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=mongosh /usr/bin/mongosh /usr/local/bin/mongosh
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 meditrack \
    && useradd --create-home --uid 10001 --gid 10001 meditrack
COPY 02_sql/ ./02_sql/
COPY 03_mongodb/ ./03_mongodb/
COPY 04_hybrid/ ./04_hybrid/
COPY 05_bonus/ ./05_bonus/
COPY scripts/sqlite_demo.py scripts/verify_roles.py scripts/demo.py ./scripts/

USER meditrack
CMD ["python", "scripts/demo.py"]

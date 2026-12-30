FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace/app

WORKDIR /workspace

COPY requirements.lock ./requirements.lock
RUN pip install --no-cache-dir -r requirements.lock

COPY app ./app
COPY db/init ./db/init
COPY fixtures ./fixtures
COPY instruction.md ./instruction.md

RUN python3 -B -c "import pg8000.dbapi, redis, search_migration; print('drivers and package import ok')"

EXPOSE 8080
CMD ["python3", "-B", "app/main.py", "serve"]

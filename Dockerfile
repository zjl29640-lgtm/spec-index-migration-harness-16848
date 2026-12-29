FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace/app

WORKDIR /workspace

COPY app ./app

RUN python3 -c "import search_migration; print('search_migration import ok')"

CMD ["python3", "-c", "import search_migration; print('ready')"]

FROM python:3.13-slim
RUN pip install --no-cache-dir uv==0.13.8
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY kiyosehaiji ./kiyosehaiji
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# 用 ENTRYPOINT 讓 Cloud Scheduler 能以 args 指定 run / weekly
ENTRYPOINT ["python", "-m", "kiyosehaiji"]

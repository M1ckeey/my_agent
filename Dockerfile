ARG PYTHON_IMAGE=python:3.12-slim-bookworm
FROM ${PYTHON_IMAGE}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --disable-pip-version-check --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home --uid 10001 loom \
    && mkdir -p reports .task_outputs /home/loom/.local/share \
    && chown loom:loom reports .task_outputs /home/loom/.local/share \
    && python -m rag.index build README.md TODO.md docs eval >/dev/null
USER loom
EXPOSE 8787
CMD ["python","-m","uvicorn","web_app:app","--host","0.0.0.0","--port","8787","--no-proxy-headers"]

# The Streamlit app in one container. See docs/self-hosting.md.
# If Docker Hub limits your pulls, build with the same image from Amazon's mirror:
#   docker compose build --build-arg PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.13-slim
ARG PYTHON_IMAGE=python:3.13-slim
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AGGIE_CACHE=/data/cache \
    AGGIE_DB=/data/planner.sqlite3 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY .streamlit/config.toml .streamlit/config.toml
COPY streamlit_app.py ./
COPY app_pages app_pages
COPY planner_app planner_app
COPY backend backend
COPY data data
COPY static static

RUN useradd --create-home --uid 10001 aggie \
    && mkdir -p /data/cache \
    && chown -R aggie:aggie /data
USER aggie
VOLUME /data
EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)"]

CMD ["streamlit", "run", "streamlit_app.py", \
     "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", \
     "--server.fileWatcherType=none"]

FROM ghcr.io/astral-sh/uv:0.11.7@sha256:240fb85ab0f263ef12f492d8476aa3a2e4e1e333f7d67fbdd923d00a506a516a AS uv
FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /project
ENV PYTHONPATH=/project/src:/project PATH="/project/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 UV_PYTHON_DOWNLOADS=never HOME=/tmp MPLCONFIGDIR=/tmp/mpl
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
COPY src/next_basket/*.py ./src/next_basket/
COPY configs/experiment.json configs/replay.json ./configs/
COPY api/*.py ./api/
COPY app/streamlit_app.py ./app/
COPY .streamlit/config.toml ./.streamlit/config.toml
USER 10001:10001
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8765", "--no-access-log", "--no-proxy-headers", "--limit-concurrency", "32"]

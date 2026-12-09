FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
RUN pip install --no-cache-dir uv==0.11.19
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY shared ./shared
COPY proto ./proto
COPY scripts/generate_proto.py ./scripts/generate_proto.py
RUN /opt/venv/bin/python scripts/generate_proto.py
COPY services ./services
COPY db ./db
RUN useradd --create-home appuser
USER appuser
ENV PATH="/opt/venv/bin:$PATH"
CMD ["uvicorn", "services.gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]

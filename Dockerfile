FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
RUN pip install --no-cache-dir uv==0.11.19
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY shared ./shared
COPY contracts ./contracts
COPY scripts ./scripts
RUN /opt/venv/bin/python scripts/generate_proto.py
COPY servicio-precios ./servicio-precios
COPY servicio-sincronizacion ./servicio-sincronizacion
COPY simulador-shopify ./simulador-shopify
COPY database ./database
RUN useradd --create-home appuser
USER appuser
ENV PATH="/opt/venv/bin:$PATH"
CMD ["python", "scripts/run.py", "precios", "--host", "0.0.0.0"]

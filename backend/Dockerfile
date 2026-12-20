FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/backend

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/pyproject.toml /app/backend/pyproject.toml
RUN pip install --upgrade pip && \
    pip install \
      "fastapi>=0.115.0,<1.0.0" \
      "uvicorn[standard]>=0.32.0,<1.0.0" \
      "sqlalchemy>=2.0.35,<3.0.0" \
      "alembic>=1.14.0,<2.0.0" \
      "psycopg[binary]>=3.2.0,<4.0.0" \
      "pydantic>=2.9.0,<3.0.0" \
      "pydantic-settings>=2.6.0,<3.0.0" \
      "email-validator>=2.2.0,<3.0.0" \
      "pyjwt>=2.9.0,<3.0.0" \
      "bcrypt>=4.2.0,<5.0.0" \
      "python-multipart>=0.0.12,<1.0.0" \
      "pandas>=2.2.0,<3.0.0" \
      "numpy>=1.26.0,<3.0.0" \
      "scikit-learn>=1.5.0,<2.0.0" \
      "xgboost>=2.1.0,<3.0.0" \
      "shap>=0.46.0,<1.0.0" \
      "joblib>=1.4.0,<2.0.0"

COPY ml /app/ml
COPY data /app/data
COPY backend /app/backend

# Bake trained ML & SHAP artifacts into the image (gitignored *.joblib)
RUN python -m ml.train

RUN adduser --disabled-password --gecos "" appuser && \
    chown -R appuser:appuser /app

USER appuser

WORKDIR /app/backend

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Кешируем слой зависимостей отдельно от исходного кода
RUN pip install --upgrade pip && \
    pip install "fastapi>=0.115.0" "uvicorn[standard]>=0.32.0" "pydantic>=2.9.0" "pydantic-settings>=2.6.0" "paho-mqtt>=2.1.0" "google-genai>=3.8.0" "httpx>=0.27.0"

RUN pip install "setuptools>=68.0"

COPY pyproject.toml ./
COPY src ./src
COPY ha/www/alice-shopping-card.js ./ha/www/alice-shopping-card.js

RUN pip install --no-deps --no-build-isolation .

RUN mkdir -p /data

EXPOSE 8126

CMD ["python", "-m", "alice_shopping.main"]

FROM python:3.12-slim

WORKDIR /app

COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps .

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
CMD ["qwen-exporter"]

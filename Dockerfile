FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install git (required for cloning target GitHub repositories during analysis)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy backend, analyzer, ML pipelines, explainability, and trained models
COPY analyzer/ ./analyzer/
COPY backend/ ./backend/
COPY explainability/ ./explainability/
COPY ml/ ./ml/
COPY models/ ./models/
COPY sample_project/ ./sample_project/

RUN mkdir -p temp_repos temp_uploads

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

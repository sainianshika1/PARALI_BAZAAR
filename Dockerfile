FROM python:3.13.9-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Create non-root runtime user
RUN addgroup --system parali && adduser --system --ingroup parali parali

# Install dependencies first for efficient layer caching
COPY requirements-ml.txt requirements-agents.txt requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend API, ML services, S3 service, and Strands agents
COPY backend ./backend

# Copy ML inference modules and model artifacts (ml/train.py is required by pickle)
COPY ml/train.py ml/preprocessing.py ml/risk_model.pkl ml/risk_model_metadata.json ./ml/

# Copy runtime-only crop datasets required by residue_estimator.py
COPY data/crop_yield.csv data/crop_coefficients.csv ./data/

RUN chown -R parali:parali /app
USER parali

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

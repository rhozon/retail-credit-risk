# Scoring API: the scorecard table and crx.api only, no training stack.
#   docker build -t retail-credit-risk-api .
#   docker run --rm -p 8000:8000 retail-credit-risk-api
#   curl -X POST localhost:8000/score -H "Content-Type: application/json" \
#        -d '{"fico_n": 690, "dti_n": 22, "revenue": 52000, "loan_amnt": 18000, "purpose": "debt_consolidation"}'
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    CRX_MODEL=/app/results/scorecard_model.json
WORKDIR /app

COPY requirements-api.txt .
RUN pip install -r requirements-api.txt

COPY crx/__init__.py crx/api.py crx/
COPY results/scorecard_model.json results/

RUN useradd --create-home --uid 10001 api
USER api

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["uvicorn", "crx.api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY app/ app/
COPY static/ static/
COPY templates/ templates/
USER 10001:10001
CMD ["python", "-m", "uvicorn", "app.main:app", "--uds", "/run/profit/app.sock"]

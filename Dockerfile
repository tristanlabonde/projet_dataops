FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

RUN mkdir -p /app/data/indexes

EXPOSE 8000

CMD ["uvicorn", "API:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]
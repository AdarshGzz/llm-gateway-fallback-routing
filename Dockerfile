FROM python:3.14-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install Python dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY app ./app

# Expose FastAPI port
EXPOSE 8000

# Start gateway
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
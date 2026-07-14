FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for pytesseract (OCR feature)
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ app/
COPY config/ config/
COPY web/ web/
COPY scripts/ scripts/

# Create output directories
RUN mkdir -p outputs outputs/_cache outputs/uploads output

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

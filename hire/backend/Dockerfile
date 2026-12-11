FROM python:3.12-slim
WORKDIR /app
# Compilers/runtimes used by the technical-test judge: Node (JavaScript), gcc/g++ (C, C++) and a JDK (Java)
RUN apt-get update && apt-get install -y --no-install-recommends nodejs gcc g++ default-jdk-headless \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

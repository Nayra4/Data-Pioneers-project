FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi uvicorn
# code + data are mounted from the project (see docker-compose.yaml)
EXPOSE 8000
CMD ["uvicorn", "mock_api.main:app", "--host", "0.0.0.0", "--port", "8000"]

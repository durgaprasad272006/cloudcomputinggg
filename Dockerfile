FROM python:3.11-slim

WORKDIR /app

COPY app.py ./
COPY static ./static

RUN mkdir -p /app/data

EXPOSE 5000

ENV HOST=0.0.0.0
ENV PORT=5000
ENV INVENTORY_DB_PATH=/app/data/inventory.db

CMD ["python3", "app.py"]

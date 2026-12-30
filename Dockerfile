FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends bubblewrap util-linux procps && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
ENV PORT=3000
EXPOSE 3000
CMD ["sh", "-c", "python app.py"]

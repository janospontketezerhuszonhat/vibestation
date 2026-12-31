FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir edge-tts
WORKDIR /app
COPY app.py index.html ./
ENV PORT=10000 PYTHONUNBUFFERED=1
EXPOSE 10000
CMD ["python","app.py"]

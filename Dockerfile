FROM python:3.11-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080 PROOFPATCH_STATE=/var/lib/proofpatch PROOFPATCH_CONTAINER=1
WORKDIR /app
RUN groupadd --gid 10001 proofpatch && useradd --uid 10001 --gid 10001 --no-create-home proofpatch \
    && install -d -o proofpatch -g proofpatch -m 700 /var/lib/proofpatch
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
USER 10001:10001
EXPOSE 8080
CMD ["python", "-B", "-m", "proofpatch.server", "--host", "0.0.0.0", "--port", "8080"]

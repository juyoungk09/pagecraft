FROM python:3.13-slim
WORKDIR /srv
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY requirements.txt .
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 fonts-nanum \
 && pip install --no-cache-dir -r requirements.txt \
 && playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*
COPY app app
COPY web web
RUN useradd -m pagecraft && mkdir /data && chown pagecraft /data
USER pagecraft
ENV PAGECRAFT_DATA=/data PAGECRAFT_ENV_FILE=/data/.env PAGECRAFT_HTTPS=1 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8760
# 작업 상태를 메모리에 두므로 프로세스는 하나만 띄운다
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8760"]

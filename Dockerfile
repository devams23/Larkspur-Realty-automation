FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY leaddesk/ leaddesk/
COPY eval/ eval/
COPY config.yaml .
# pack/ and results/ are mounted by docker-compose, so new source files need no rebuild.
CMD ["sh", "-c", "python -m leaddesk && python eval/score.py"]

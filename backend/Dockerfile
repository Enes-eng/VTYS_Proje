FROM python:3.13-slim
WORKDIR /srv/backend
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY db /srv/db
CMD ["sh", "-c", "python -m app.migrate && python -m app.workers"]

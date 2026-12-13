FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp BEACON_FILE=/tmp/beacon.sqlite3
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY desk desk
COPY samples samples
COPY tests tests
USER 10001:10001
EXPOSE 8010
CMD ["python","-m","uvicorn","desk.app:app","--host","0.0.0.0","--port","8010","--no-access-log"]

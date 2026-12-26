FROM python:3.12-slim
WORKDIR /app
ENV U2NET_HOME=/app/models MODEL=u2netp OMP_NUM_THREADS=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# download the AI model while building, so the first visitor doesn't wait
RUN python -c "from rembg import new_session; new_session('u2netp')"
COPY . .
CMD gunicorn --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 4 --timeout 180 app:app

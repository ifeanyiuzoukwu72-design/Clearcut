FROM python:3.12-slim
WORKDIR /app
ENV MALLOC_ARENA_MAX=2 OMP_NUM_THREADS=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# download the AI model while building
RUN python -c "import urllib.request as u; u.urlretrieve('https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx', 'u2netp.onnx')"
COPY . .
CMD gunicorn --bind 0.0.0.0:${PORT:-10000} --workers 1 --threads 2 --timeout 180 app:app

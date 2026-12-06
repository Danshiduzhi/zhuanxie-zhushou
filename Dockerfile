# 转写助手 · 服务器模式镜像
#
# 构建:  docker build -t zhuanxie-server .
# 运行:  docker run -d -p 8765:8765 -v zx-data:/data \
#          -e ZX_TOKEN=换成你的令牌 zhuanxie-server
#
# GPU（可选）: 需要宿主机装 nvidia-container-toolkit, 运行时加 --gpus all,
#             并把镜像换成 nvidia/cuda 基底, 见 docs/DEPLOY.md

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ZX_DATA_DIR=/data \
    HF_ENDPOINT=https://hf-mirror.com \
    HF_HUB_DOWNLOAD_TIMEOUT=600

# ffmpeg 处理音视频; 字体供 OCR 测试用, 生产可不装
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg tini \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先装依赖, 利用镜像层缓存
COPY requirements-server.txt /app/requirements-server.txt
RUN pip install --no-cache-dir -r requirements-server.txt

# 再拷代码
COPY app.py pipeline.py /app/
COPY backend /app/backend
COPY frontend /app/frontend
COPY installer /app/installer
COPY tools /app/tools

# 数据卷: 视频/音频/文档/配置/日志都在这里
RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=3).status==200 else 1)"

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python", "app.py", "--mode", "server", "--host", "0.0.0.0", "--port", "8765"]

# 三种部署形态

同一套代码，三种运行方式。差别只在**谁来跑模型**，功能本身不裁剪。

| | 手机（方案一） | 桌面（方案二） | 服务器（方案三） |
|---|---|---|---|
| 形态 | PWA / APK | Windows / macOS / Linux 桌面程序 | Docker / systemd 服务 |
| 识别 | 调你自己的 ASR API | 本机 GPU/CPU 跑 Whisper | 服务器 GPU 跑 Whisper |
| 成本 | 按 API 计费 | 一次装好，零边际成本 | 机器 + 电费 |
| 适合 | 随手录、外出 | 个人日常、隐私素材 | 团队共用、批量、长音频 |
| 功能 | 转写 + AI 整理 + 导出 | 全部 | 全部 + 多任务并发 |

---

## 方案一：手机

已实现，`mobile/` 目录，PWA + Android 壳。

两条路：

1. **自带 API**：录音 → 上传到用户配置的识别 API（硅基流动 / OpenAI 兼容）→ 出文字
2. **连自建服务**：在设置里填服务器地址和令牌，录音直接传到自己的电脑或服务器，
   由那边跑 Whisper（准确率最高，不花 API 钱）

第 2 条是这次新增的，见下面「手机连自建服务」。

---

## 方案二：桌面

Windows 用 `dist\Scribe_Setup_*.exe` 安装；Linux/macOS 直接 `python app.py` 运行。

功能全开：本地模型、热词、AI 校对、总结、存疑试听、画面字幕核对、四件套输出。
所谓"压缩"只体现在**性能自适应**上：显存小就降精度/降档位，没显卡就用 CPU 或 turbo 模型，
不是砍功能。

```bash
# macOS / Linux 源码运行
pip install -r requirements-server.txt pywebview
python app.py
```

---

## 方案三：服务器

### Docker（推荐）

```bash
cp .env.example .env
# 编辑 .env，设置 ZX_TOKEN 为一串随机字符
docker compose up -d
curl http://127.0.0.1:8765/healthz
```

数据落在 `./data`（视频、音频、文档、配置、日志）。模型可挂载宿主机已有目录省流量。

**GPU**：镜像默认 CPU 版。要用显卡：

1. 宿主机装 `nvidia-container-toolkit`
2. 把 `Dockerfile` 第一行换成 `FROM nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04`，
   并补 `apt install python3.12 python3-pip`（或改用 conda 镜像）
3. `docker-compose.yml` 里取消 `deploy.resources` 注释
4. 启动加 `--gpus all`（compose 已在 deploy 段声明）

### systemd（裸机）

```bash
sudo useradd -r -s /usr/sbin/nologin zhuanxie
sudo mkdir -p /opt/zhuanxie /var/lib/zhuanxie
sudo cp -r . /opt/zhuanxie
sudo python3 -m venv /opt/zhuanxie/venv
sudo /opt/zhuanxie/venv/bin/pip install -r /opt/zhuanxie/requirements-server.txt

echo 'ZX_TOKEN=换成随机串' | sudo tee /etc/zhuanxie.env
sudo chmod 600 /etc/zhuanxie.env

sudo cp /opt/zhuanxie/deploy/zhuanxie.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now zhuanxie
curl http://127.0.0.1:8765/healthz
```

### 反向代理（HTTPS）

手机连自建服务必须 HTTPS（浏览器只允许安全上下文用麦克风）。

```nginx
server {
    listen 443 ssl http2;
    server_name zx.example.com;

    ssl_certificate     /etc/letsencrypt/live/zx.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/zx.example.com/privkey.pem;

    client_max_body_size 8G;      # 大视频上传

    location / {
        proxy_pass         http://127.0.0.1:8765;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_read_timeout 3600s;  # 长任务轮询
        proxy_send_timeout 3600s;
    }
}
```

### 并发

- 环境变量 `ZX_WORKERS`（或 `--workers`）控制并行任务数
- **不填则按硬件自动决定**：
  - 显存 ≥ 20 GB → 3；≥ 12 GB → 2；< 12 GB → 1
  - 纯 CPU → 核数一半（最多 4）
- 实测：8 GB 显存并发跑 2 个 large-v3 会互相挤显存，速度反而不如串行
- 模型按配置缓存并加锁，多个 worker 不会把同一模型加载两份
- 多个 worker 共用同一份 `tasks.json`，任务领取是原子操作，不会重复处理

---

## 手机连自建服务

1. 服务器上设 `ZX_TOKEN`，用 `--mode server` 启动
2. 手机打开 PWA（或 APK）→ 设置 → 服务端
3. 填地址 `https://zx.example.com`、令牌、点「测试连接」
4. 之后录音直接上传到服务器，转写结果在手机上查看、复制、保存

> 桌面端也能当服务器用：`python app.py --mode server --host 0.0.0.0 --port 8765`，
> 手机和电脑在同一局域网即可连。令牌默认随机生成，写在工作目录的 `app.url` 里。

---

## 安全

- 所有 `/api/*` 需要 `X-Token`，令牌来自 `ZX_TOKEN` 环境变量或 `--token`
- 令牌别写进命令行（`ps` 可见），用环境变量或 `EnvironmentFile`
- 公网部署务必套 HTTPS，并用防火墙只放行 443
- 用户数据（原始视频、转写稿）在数据目录里，按需做备份与清理

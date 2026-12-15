# 部署（给评审 / 试用用）

> 本文档对应 `interdefense-agent`（答辩复盘）版本；旧版 `myagent` 的部署步骤仍基本适用。

目标：把一个**公网 HTTPS 地址 + 评审账号**交给大赛评委。
本机开发不需要这些步骤——没有 `auth.json` 时系统默认**不启用登录**。

## 一、准备

- Linux 服务器（Ubuntu 22.04 / Debian 12 均可），1 核 2G 起步
- Python 3.10+
- Node.js 22+（只在构建前端时需要）
- 一个模型 API 密钥：默认 DeepSeek；如需项目级预算控制，可切到 Kimi（见「额度控制」）

## 二、安装

```bash
git clone https://github.com/xunzhekafei/interdefense-agent.git
cd interdefense-agent
python3 -m venv .venv
.venv/bin/pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements-lock.txt
cd frontend && npm ci && npm run build && cd ..
```

语音是可选功能，两种装法二选一：

- **只用文字**：不装任何语音依赖。`/api/health` 里 `speech.asr=false`，麦克风按钮不出现，
  其余功能完全正常。
- **要语音（CPU，推荐）**：只装一个包，**不要**装 `requirements-speech.txt` 里的 CUDA 依赖：

  ```bash
  .venv/bin/pip install "faster-whisper>=1.2,<2"
  ```

  启动时设 `WHISPER_DEVICE=cpu`、`WHISPER_MODEL=small`（约 460MB，首次使用
  自动下载；国内先 `export HF_ENDPOINT=https://hf-mirror.com`）。
  2C2G 内存偏紧：模型常驻约 500MB–1GB。实测 2 vCPU / 1.6 GiB 的机器，
  文字练习约 15–25 人同时进行、语音 2–3 人、报告 2 份；混合使用控制在 10 人左右。
  建议至少加 2 GB swap，避免 OOM 直接杀进程：

  ```bash
  sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
  sudo mkswap /swapfile && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
  ```

### PPT 生成（可选）

「从讲稿生成 PPT」需要服务端有 Node.js 18+ 和 pptxgenjs：

```bash
cd /opt/interdefense-agent/tools/deck
npm install --omit=dev
```

运行时后端会调用 `node tools/deck/build_deck.js` 渲染 `.pptx`。缺 Node 时该接口返回 503，
其余功能不受影响。PDF 讲稿解析依赖 `pypdf`，已包含在 `requirements-lock.txt` 里。

**页面预览**（逐页查看 PPT 效果）需要额外的渲染器：
- Windows：本机安装 PowerPoint 即可（后端通过 COM 导出页面图片）；
- Linux：`sudo apt install libreoffice poppler-utils`（LibreOffice 转 PDF + pdftoppm 出图）。

两者都没有时，预览接口返回 503；生成与下载不受影响。

只装生产运行依赖时，把上面的 `requirements-lock.txt` 换成
`requirements-web-lock.txt`（不含 pytest 等开发工具）。

### Docker（可选，推荐用于换机复现）

```bash
cp .env.example .env
# 编辑 .env：填 ANTHROPIC_API_KEY；公网部署把 WEB_ALLOWED_HOSTS 改成域名
docker compose up --build -d
```

镜像里默认 `APP_ENV=prod`，`/docs`、`/redoc`、`/openapi.json` 关闭；数据目录
`./.web-data` 挂载到宿主机。升级时 `git pull && docker compose up --build -d`。

## 三、账号、管理员与邀请码

**管理员 / 评审账号**（能查看全部场次）：

```bash
.venv/bin/python -m backend.auth add admin
# 交互式输入密码（至少 6 位）
.venv/bin/python -m backend.auth list
```

然后在服务环境文件里指定管理员，否则没有账号拥有全局视图：

```bash
# /etc/interdefense.env
ADMIN_USERS=admin
```

**试用者邀请码**（每人一个码，输码即进入，不需要密码）：

```bash
.venv/bin/python -m backend.participants create --count 30 --channel campus
# 输出：邀请码 / 渠道 / 标签 / 参与者 ID
.venv/bin/python -m backend.participants list
.venv/bin/python -m backend.participants revoke <邀请码>   # 撤销后已签发的 token 也失效
```

- 场次按账号隔离：邀请码用户只能看到自己的练习记录，管理员看全部。
- 邀请码可重复输入（换设备/清 Cookie 后回到同一个参与者），**不要多人共用一个码**。
- 参与者数据在 `.web-data/participants.sqlite3`，和面试库一样不进 git。

**升级已有部署**：旧场次没有 owner，默认只有管理员能看到。确认归属后可以这样回填：

```bash
.venv/bin/python - <<'PY'
import sqlite3
db = sqlite3.connect(".web-data/interviews.sqlite3")
db.execute("UPDATE sessions SET owner='trial' WHERE owner IS NULL")
db.commit()
print("updated", db.total_changes)
PY
```

账号写在 `.web-data/auth.json`，**不会进 git**。

## 四、启动

```bash
export APP_ENV="prod"                  # 关闭 /docs、/redoc、/openapi.json
export PROVIDER="deepseek"             # 默认值，写出来只是让配置一目了然
export ANTHROPIC_API_KEY="你的密钥"    # DeepSeek 使用 x-api-key；切到 Kimi 时自动改用 Bearer
export WEB_ALLOWED_HOSTS="你的域名或隧道地址"
.venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

可选环境变量：

| 变量 | 作用 |
| --- | --- |
| `APP_ENV` | 设 `prod` 关闭 `/docs`、`/redoc`、`/openapi.json`；默认开发模式保留 Swagger |
| `PROVIDER` | `deepseek`（默认）/ `kimi` / `custom` |
| `MODEL` | 默认 `claude-haiku-4-5`；一般不用改 |
| `REASONING_EFFORT` | Kimi 推理深度（仅 `PROVIDER=kimi` 时生效），默认 `low`；报告质量不够时设 `high`。若接口报 400 且提到 `output_config`，设 `off` 关闭该字段 |
| `WORKFLOW_MAX_PARALLEL` | 单份报告内部的并行模型请求数，默认 8。Kimi 未到 Tier1 时并发只有 1，设 `1` 避免 429 |
| `TURN_MAX_CONCURRENT` | 同时进行的问答轮次，默认 8。调到 1 可退回旧版串行行为 |
| `REPORT_MAX_CONCURRENT` | 同时生成的报告数，默认 2；占满时用户会收到「报告较多，请稍后再试」 |
| `TRANSCRIBE_MAX_CONCURRENT` | 同时转写的录音数，默认 1；占满时返回 503，提示几秒后重试 |
| `SLIDES_PREVIEW_MAX_CONCURRENT` | 同时渲染的 PPT 预览数，默认 1（LibreOffice 很吃内存） |
| `SLIDES_BUILD_MAX_CONCURRENT` | 同时生成的 PPT 文件数，默认 2 |
| `SLIDES_OUTLINE_MAX_CONCURRENT` | 同时请求大模型生成大纲的数量，默认 3；占满时自动回退规则大纲 |
| `DAILY_REPORT_LIMIT` | 每个账号/邀请码每天最多生成多少份报告，默认 10 |
| `DAILY_SLIDES_LIMIT` | 每个账号/邀请码每天最多生成多少份 PPT，默认 10 |
| `IMAGE_PROVIDER` | PPT 配图生图服务：`zhipu` / `ark` / `siliconflow` / `openai_compatible` / `volc_visual` / `placeholder`；留空则关闭 AI 配图 |
| `VOLC_ACCESS_KEY` / `VOLC_SECRET_KEY` | `volc_visual`（火山引擎智能视觉服务，AK/SK V4 签名）使用；不能用方舟 API Key 代替 |
| `VOLC_VISUAL_REQ_KEY` | `volc_visual` 的模型标识，默认 `high_aes_general_v30l_zt2i`（通用3.0文生图） |
| `IMAGE_API_KEY` | 生图服务密钥；`placeholder` 不需要 |
| `IMAGE_BASE_URL` / `IMAGE_MODEL` / `IMAGE_SIZE` | 可选覆盖生图地址、模型、尺寸 |
| `DAILY_IMAGE_LIMIT` | 每个账号/邀请码每天最多 AI 生成多少张配图，默认 10（上传图片不占额度） |
| `IMAGE_MAX_CONCURRENT` | 同时生成图片的数量，默认 1 |
| `SLIDE_ASSET_TTL_DAYS` | 配图资产保留天数，默认 7 天，启动时清理过期文件 |
| `RATE_LIMIT_PER_MINUTE` | 每个已登录账号每分钟的 `/api/` 请求上限，默认 60；登录/邀请码接口按 IP 计 |
| `RATE_LIMIT_SESSION_PER_HOUR` | 每场次每小时的请求上限，默认 30 |
| `AUTH_SECRET` | 签名登录 cookie 的密钥；不设会自动生成 `.web-data/auth_secret` |
| `AUTH_TTL_DAYS` | 登录有效期，默认 7 天 |
| `ADMIN_USERS` | 能查看全部场次的账号，逗号分隔；不设则没有全局视图 |
| `WEB_ALLOWED_HOSTS` | 允许的 Host，逗号分隔；公网部署**必须**加上域名/隧道地址 |
| `WEB_ALLOWED_ORIGINS` | 额外的跨源来源；同源请求自动放行，一般不用设 |
| `WHISPER_DEVICE` | `cpu` / `cuda` / `auto`（默认）。没有显卡就用 `cpu` |
| `WHISPER_MODEL` | 默认 CPU 下用 `small`；有显卡可用 `large-v3-turbo`（约 1.6GB，中文更准） |
| `HF_ENDPOINT` | 首次下载模型走镜像：`https://hf-mirror.com` |

### 登录与会话安全

- 登出会把账号的 token 版本号 +1，已签发但未过期的 cookie 立即作废（同账号其它设备也会下线）；
  只删除浏览器 cookie 已不足以保证安全。
- 连续登录失败按「客户端 IP」与「IP + 用户名」各计一次：第 5 次起锁 60 秒，之后逐次翻倍，
  上限 15 分钟。重启服务会清零计数。经 nginx / Tunnel 反代后 `client.host` 通常是
  127.0.0.1，限流会退化为全局计数——单用户评审场景可接受。
- 所有 HTTP 响应带 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`
  与 CSP；HTTPS 请求（或 `X-Forwarded-Proto: https`）额外带 HSTS。
  `/docs` 豁免 CSP，因为 Swagger UI 从 CDN 加载。nginx 自己加同名头时后端不覆盖。
- 应用日志为 JSON 行，带 `request_id`；响应头 `X-Request-ID` 可直接用于串联一次请求。
- `/api/` 默认每 IP 60 次/分钟、每场次 30 次/小时；超限返回 429 和 `Retry-After`。
  经 nginx / Tunnel 反代后 `client.host` 通常是 127.0.0.1，IP 维度会退化为全局计数。

用 systemd 托管（示例）：

```ini
[Unit]
Description=InterDefense Studio
After=network.target

[Service]
WorkingDirectory=/opt/interdefense-agent
Environment=APP_ENV=prod
Environment=PROVIDER=deepseek
Environment=ANTHROPIC_API_KEY=你的密钥
Environment=WEB_ALLOWED_HOSTS=你的域名
Environment=WHISPER_DEVICE=cpu
Environment=WHISPER_MODEL=small
Environment=HF_ENDPOINT=https://hf-mirror.com
ExecStart=/opt/interdefense-agent/.venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

## 五、HTTPS（二选一）

麦克风权限和 WebSocket 都要求安全上下文，**不能用纯 HTTP 给评审**。

### A. 没有域名：Cloudflare Tunnel（推荐，最快）

```bash
curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o cloudflared
chmod +x cloudflared
./cloudflared tunnel --url http://127.0.0.1:8000
```

它会打印一个 `https://xxx.trycloudflare.com`，HTTPS 和 WebSocket 都能用。
把这个域名加到 `WEB_ALLOWED_HOSTS` 后重启服务。

> 临时地址每次重启都会变。比赛期间可以 `cloudflared tunnel login` 建命名隧道
> 固定域名（仍然免费，需要 Cloudflare 账号）。

### B. 有域名：nginx + Let's Encrypt

```bash
sudo apt install nginx certbot python3-certbot-nginx
sudo certbot --nginx -d 你的域名
```

nginx 关键片段（WebSocket 必须加 Upgrade 头）：

```nginx
# 300 MB 的 PPT 上传；默认 1 MB 会直接 413
client_max_body_size 320m;
client_body_timeout 300s;

location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

## 六、部署前检查

- [ ] `curl https://你的地址/api/health` 返回 200
- [ ] `curl https://你的地址/readyz` 返回 200（库可写、磁盘够、模型已配置）
- [ ] `curl https://你的地址/metrics` 返回 200（Prometheus 文本格式）
- [ ] 需要容量数据时：`python tools/load_test.py --url https://你的地址/api/health`
- [ ] 浏览器打开地址 → 出现登录页
- [ ] 用评审账号登录 → 能看到界面
- [ ] 界面里**没有**学校、姓名、指导教师
- [ ] `/api/sessions` 里**没有**测试记录（有就「立即结束 → 删除记录」清掉）
- [ ] 手机打开同一地址，能「添加到主屏幕」，图标打开后无地址栏
- [ ] 上传一份 `.docx` 讲稿，能正确解析出段落
- [ ] 答辩场景跑一场：摘要卡 → 追问 → 报告（四维是答辩四维）
- [ ] HTTPS 下点麦克风能弹出授权；说话后转写结果能填进输入框
- [ ] `git status` 干净，密钥和账号文件都没进仓库

## 七、额度控制（可选）

默认使用 DeepSeek：只能给**账户**充值，不能给单个 key 设上限。
如果需要给评审单独限预算，可以切到 Kimi（`PROVIDER=kimi`），按项目设日/月预算：

1. 先完成个人实名认证（未认证只能有 1 个项目、10 个 key，分不出评审项目）
2. 控制台顶部切到新项目（例如 `myagent-reviewer`）
3. 项目设置 → 项目预算/限速设置 → 日预算、月预算（例如 ¥10/天、¥50/月）
4. 在**这个项目下**创建 API Key，填到服务器环境变量

并发也按**累计充值**分档：Tier0（¥0）只有 1 路并发、3 RPM，报告 workflow 的
8 路并行会直接 429。**至少充值 ¥50 到 Tier1**（15 路并发）；不想充值就把
`WORKFLOW_MAX_PARALLEL` 设成 `1`，代价是报告变慢。项目预算只限制花多少，
不影响余额和并发档位。

达到预算后该项目下所有请求都会被拒绝，其他项目不受影响。
注意计费有约 10 分钟延迟，预算别设得刚好够用，留 20–30% 余量。

## 八、安全

- `AUTH_SECRET` 泄露等于任何人都能伪造登录 cookie；用长随机串，不要提交
- API 密钥只放在服务器环境变量里，不要写进代码或前端
- 如使用 Kimi，给项目设日/月预算，防止链接被刷
- 评审结束后可以删除 `.web-data/auth.json` 或直接停服务

## 九、备份与恢复

数据库在 `.web-data/interviews.sqlite3`（WAL 模式），账号文件在同目录。
**不要直接 `cp` 正在写入的数据库**——可能拿到半写状态。用脚本的一致快照：

```bash
python tools/backup.py                    # 生成 .web-data/backups/<时间戳>/
python tools/backup.py --keep 14          # 只保留最近 14 份
```

每份备份包含 `interviews.sqlite3`、`auth.json`、`auth_secret`（存在时）。
POSIX 上备份目录自动设为 0700、文件 0600；`.web-data` 已被 gitignore，
不要把备份上传到仓库或网盘。

### 定时备份（systemd timer）

仓库带了 `deploy/interdefense-backup.service` 和 `.timer`，默认每天 03:30 备份、保留 14 份：

```bash
sudo cp deploy/interdefense-backup.service deploy/interdefense-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now interdefense-backup.timer
systemctl list-timers interdefense-backup.timer
```

手动验证一次：

```bash
sudo systemctl start interdefense-backup.service
ls -lt .web-data/backups | head
```

如果项目不在 `/opt/interdefense-agent` 或运行用户不是 `admin`，先改这两个 unit 里的
`WorkingDirectory` / `User` / `ExecStart`。`Persistent=true` 会在关机错过时间后补跑。

恢复前**必须先停服务**，否则运行中的进程会继续写旧库：

```bash
sudo systemctl stop interdefense
python tools/backup.py --restore .web-data/backups/20261110-120000
sudo systemctl start interdefense
```

脚本会先做 `PRAGMA integrity_check`，校验失败拒绝恢复；并把当前库另存为
`interviews.sqlite3.pre-restore-<时间戳>`，恢复错了还能回退。
旧的 `-wal/-shm` 会被移除，因为它们属于恢复前的库。

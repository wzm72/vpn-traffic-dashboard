# Google VPS · 流量观测台

基于 **GitHub Pages + GitHub Actions + GCP Cloud Monitoring API** 的零运维、零成本多节点出站流量观测面板。

## 架构说明

- **采集脚本**（`scripts/collect.py`）：仅依赖 Python 3 标准库，调用 GCP Cloud Monitoring API 统计新加坡（`asia-southeast1`）与美国（`us-west2`）节点的本月官方出站字节数（`compute.googleapis.com/instance/network/sent_bytes_count`），脱敏后生成 `data/YYYY-MM.json` 与 `data/index.json`。
- **定时调度**（`.github/workflows/collect.yml`）：每 2 小时自动采集一次（支持手动触发），仅在数据变化时自动提交。
- **静态前端**（`index.html`、`assets/style.css`、`assets/app.js`）：移动端优先的响应式看板，支持总配额进度条、分节点 `50 GiB` 停服红线状态监控、日均速率与月末预测、月份切换以及深/浅色主题切换。

## 本地预览

1. 拉取当前月份实时快照（本地通过已登录的 `gcloud` 获取临时 Token）：
   ```bash
   GCP_PROJECT_ID=<your-gcp-project-id> python scripts/collect.py
   ```
2. 启动本地静态服务预览页面：
   ```bash
   python -m http.server 8080
   ```
   浏览器打开 `http://localhost:8080` 。

## 上线 GitHub Pages 与自动化采集

1. 创建公开 GitHub 仓库并推送本项目，在仓库 **Settings -> Pages** 中启用 `main` 分支根目录部署。
2. 在 GCP 创建只读 Service Account，仅授予 `roles/monitoring.viewer` 权限。
3. 在 GitHub 仓库 **Settings -> Secrets and variables -> Actions** 中配置：
   - `GCP_PROJECT_ID`：GCP 项目 ID
   - `GCP_SA_KEY`：只读 Service Account JSON 密钥（或改用 Workload Identity Federation）
4. 在 Actions 页面手动执行一次 `Collect GCP VPN Traffic Snapshot` 验证定时任务正常。

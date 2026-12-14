# Google VPS · 流量观测台

基于 **GitHub Pages + GitHub Actions + GCP Cloud Monitoring API** 的零运维、零成本多节点出站流量观测面板。

## 架构说明

- **采集脚本**（`scripts/collect.py`）：仅依赖 Python 3 标准库，调用 GCP Cloud Monitoring API 统计新加坡（`asia-southeast1`）、美国（`us-west2`）与台湾（`asia-east1`）节点的本月官方出站字节数（`compute.googleapis.com/instance/network/sent_bytes_count`）与实例运行时长（`compute.googleapis.com/instance/uptime`），结合 GCP 按需公开单价估算各机费用，脱敏后生成 `data/YYYY-MM.json` 与 `data/index.json`。
- **采集调度**（`.github/workflows/collect.yml`）：已取消定时构建，仅支持手动触发（Actions 页面 `Run workflow` 或 `gh workflow run collect.yml`），仅在数据变化时自动提交。
- **静态前端**（`index.html`、`assets/style.css`、`assets/app.js`）：移动端优先的响应式看板，支持总配额进度条、分节点 `50 GiB` 停服红线状态监控、分机器费用估算与月末预测、日均速率与月末预测、月份切换以及深/浅色主题切换。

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
2. 在 GCP 启用 `IAM Service Account Credentials API`（`iamcredentials.googleapis.com`），创建只读 Service Account（仅授予 `roles/monitoring.viewer` 权限），并配置 Workload Identity Federation（OIDC）绑定当前 GitHub 仓库。
3. 在 GitHub 仓库 **Settings -> Secrets and variables -> Actions** 中配置以下 3 个 Secret：
   - `GCP_PROJECT_ID`：GCP 项目 ID
   - `GCP_WIF_PROVIDER`：Workload Identity Provider 完整资源名
   - `GCP_SA_EMAIL`：只读 Service Account 邮箱
4. 在 Actions 页面手动执行一次 `Collect GCP VPN Traffic Snapshot` 验证零私钥采集自动提交正常。

访问查看检测地址 https://wzm72.github.io/vpn-traffic-dashboard/

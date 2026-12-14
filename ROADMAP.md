# ROADMAP

## 当前阶段

已正式上线运行：GitHub Pages 静态观测台已发布，GitHub Actions 定时构建已关闭，采集改为仅手动触发（通过 GCP Workload Identity Federation 零私钥采集出站流量并更新快照）。

## 已完成

- 初始化项目结构（`.gitignore`、`.env.example`、`README.md`）。
- 实现零第三方依赖的 GCP Cloud Monitoring 采集脚本 `scripts/collect.py`，并通过 `py_compile` 校验。
- 实现基于 GCP Workload Identity Federation（零私钥 OIDC）的定时采集工作流 `.github/workflows/collect.yml`（每天东八区 `08:40` 与 `17:20` 自动触发，支持手动触发）。
- 实现响应式静态观测面板（`index.html`、`assets/style.css`、`assets/app.js`），支持总量进度条、分节点 50 GiB 红线监控、速率与月末预测、月份切换与深/浅色模式，并通过 `node --check` 校验。
- 在 GCP 创建只读 Service Account（仅授予 `roles/monitoring.viewer`）及严格限定本仓库的 Workload Identity Pool 与 OIDC Provider。
- 推送代码至 GitHub，开启 GitHub Pages，完成首次线上 GitHub Actions 零私钥采集并自动提交快照（`snapshot_count: 2`）。
- 完成线上站点及快照 JSON（`/`、`data/index.json`、`data/2026-11.json`）HTTP 200 访问验证。
- 跨月自动切换验证通过：GitHub Actions 已于 `2026-12-01` 自动生成 `data/2026-12.json` 并更新 `data/index.json`。
- 在采集脚本与前端接入台湾节点（`vpn-tw` / `asia-east1-b`），将每日明细聚合重构为按 `NODE_SPECS` 动态生成，总配额调整为 `150 GiB`（单节点 `50 GiB`），并按节点创建时间过滤历史月份。
- 实现单机与月度费用估算（方案 ①）：复用现有 `roles/monitoring.viewer` 权限增采 `compute.googleapis.com/instance/uptime` 运行时长，结合各区域按需公开单价（Compute / IPv4 / `10 GiB pd-standard` / `$0.23/GiB` 中国大陆回程流量）输出本月费用明细与月末预测，并在前端新增「本月费用估算」卡片。
- 完成新加坡节点（`vpn-sg`）关闭返还后的生命周期适配：支持 `deleted_at` 停计与「已返还」标签展示，当月保留已产生流量与费用且停止月末预测增长，次月起自动排除该节点。

## 待验证

- 台湾节点、单机费用估算及 `vpn-sg` 已返还状态改动尚未提交并推送至远端仓库，推送后需确认 GitHub Pages 页面展示效果及 GitHub Actions 定时采集正常更新数据。

## 待办

- 按需决定是否后续在 GCP 控制台开启 Billing Export to BigQuery 以获取财务级精确账单（含赠金抵扣）。

## 最近验证

- 2026-12-14：取消 `.github/workflows/collect.yml` 的 `schedule` 定时触发（原每天东八区 `08:40`、`17:20` 两次），工作流仅保留 `workflow_dispatch` 手动触发。
- 2026-12-03：已在 GCP 删除返还 `vpn-sg` 实例及引导盘，并在看板标记 `deleted_at`（`2026-12-03T06:52:00Z`）；本地重采 `2026-12` 快照验证通过（`total=2.0319 GiB`，已产生 `$5.61`，月末预计降至 `$60.21`，`sg` 停止计费预测）。
- 2026-12-03：完成单机费用估算（方案 ①）与前端卡片开发，通过 `py_compile` 与 `node --check` 校验；本地实测采集 `2026-11`（总计 `0.2341 GiB`，估算 `$2.41`）与 `2026-12`（总计 `1.8922 GiB`，已产生估算 `$5.54`、月末预计 `$78.26`，其中 `sg=$1.46`、`us=$2.75`、`tw=$1.33`）全部通过。
- 2026-11-30：调整 `.github/workflows/collect.yml` 定时策略为每天东八区 `08:40` 与 `17:20` 执行 2 次并推送上线。
- 2026-11-30：调整 `.github/workflows/collect.yml` 定时策略为东八区 08:00–19:00 每 2 小时、19:00–次日 08:00 每 5 小时并推送上线。
- 2026-11-30：首次线上 GitHub Actions（`Collect GCP VPN Traffic Snapshot`）运行成功（`success`），自动更新 `2026-11` 快照至 `0.148 GiB`（`snapshot_count=2`）；GitHub Pages 构建成功，线上页面与数据接口均返回 `HTTP 200`。
- 2026-11-30：完成 GCP 只读 Service Account、`github-actions-pool`、`github-oidc-provider` 及 `roles/iam.workloadIdentityUser` 绑定核验。

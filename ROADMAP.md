# ROADMAP

## 当前阶段

已正式上线运行：GitHub Pages 静态观测台已发布，GitHub Actions 每天按东八区时间 `08:40` 与 `17:20` 执行 2 次（通过 GCP Workload Identity Federation 零私钥自动采集出站流量并更新快照）。

## 已完成

- 初始化项目结构（`.gitignore`、`.env.example`、`README.md`）。
- 实现零第三方依赖的 GCP Cloud Monitoring 采集脚本 `scripts/collect.py`，并通过 `py_compile` 校验。
- 实现基于 GCP Workload Identity Federation（零私钥 OIDC）的定时采集工作流 `.github/workflows/collect.yml`（每天东八区 `08:40` 与 `17:20` 自动触发，支持手动触发）。
- 实现响应式静态观测面板（`index.html`、`assets/style.css`、`assets/app.js`），支持总量进度条、分节点 50 GiB 红线监控、速率与月末预测、月份切换与深/浅色模式，并通过 `node --check` 校验。
- 在 GCP 创建只读 Service Account（仅授予 `roles/monitoring.viewer`）及严格限定本仓库的 Workload Identity Pool 与 OIDC Provider。
- 推送代码至 GitHub，开启 GitHub Pages，完成首次线上 GitHub Actions 零私钥采集并自动提交快照（`snapshot_count: 2`）。
- 完成线上站点及快照 JSON（`/`、`data/index.json`、`data/2026-11.json`）HTTP 200 访问验证。

## 待验证

- 跨月自动切换时次月 1 号生成新月份 JSON 快照的首次运行表现。

## 待办

- 暂无阻塞事项，按需观察后续定时采集。

## 最近验证

- 2026-11-30：调整 `.github/workflows/collect.yml` 定时策略为每天东八区 `08:40` 与 `17:20` 执行 2 次并推送上线。
- 2026-11-30：调整 `.github/workflows/collect.yml` 定时策略为东八区 08:00–19:00 每 2 小时、19:00–次日 08:00 每 5 小时并推送上线。
- 2026-11-30：首次线上 GitHub Actions（`Collect GCP VPN Traffic Snapshot`）运行成功（`success`），自动更新 `2026-11` 快照至 `0.148 GiB`（`snapshot_count=2`）；GitHub Pages 构建成功，线上页面与数据接口均返回 `HTTP 200`。
- 2026-11-30：完成 GCP 只读 Service Account、`github-actions-pool`、`github-oidc-provider` 及 `roles/iam.workloadIdentityUser` 绑定核验。

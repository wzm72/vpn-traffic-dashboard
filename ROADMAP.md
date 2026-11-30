# ROADMAP

## 当前阶段

已完成本地站点开发、真实数据校验以及 GCP 只读 Service Account 与 Workload Identity Federation（零私钥）配置；准备绑定 GitHub 远端并推送上线。

## 已完成

- 初始化项目结构（`.gitignore`、`.env.example`、`README.md`）。
- 实现零第三方依赖的 GCP Cloud Monitoring 采集脚本 `scripts/collect.py`，并通过 `py_compile` 校验。
- 实现基于 GCP Workload Identity Federation（零私钥 OIDC）的定时采集工作流 `.github/workflows/collect.yml`（每 2 小时自动触发，支持手动触发）。
- 实现响应式静态观测面板（`index.html`、`assets/style.css`、`assets/app.js`），支持总量进度条、分节点 50 GiB 红线监控、速率与月末预测、月份切换与深/浅色模式，并通过 `node --check` 校验。
- 拉取 `2026-11` 真实出站快照至 `data/2026-11.json` 与 `data/index.json`，完成敏感信息零泄漏扫描与本地 HTTP 200 静态访问验证。
- 在 GCP 创建只读 Service Account（仅授予 `roles/monitoring.viewer`）及严格限定本仓库的 Workload Identity Pool 与 OIDC Provider。

## 待验证

- GitHub Actions 线上零私钥定时采集与自动提交工作流。
- GitHub Pages 线上页面访问与移动端展示效果。

## 待办

- 推送本地 `main` 分支到 GitHub 远端仓库。
- 在 GCP 控制台一键启用 `IAM Service Account Credentials API`（`iamcredentials.googleapis.com`）。
- 在 GitHub 仓库配置 3 个 Actions Secrets（`GCP_PROJECT_ID`、`GCP_WIF_PROVIDER`、`GCP_SA_EMAIL`）。
- 启用 GitHub Pages 并手动运行一次 Actions 工作流验证上线。

## 最近验证

- 2026-11-30：完成 GCP 只读 Service Account、`github-actions-pool`、`github-oidc-provider` 及 `roles/iam.workloadIdentityUser` 绑定核验。
- 2026-11-30：完成 `py_compile`、`node --check`、`scripts/collect.py` 真实数据拉取（`2026-11` 总出站 `0.1474 GiB`）、隐私字段扫描及本地 HTTP 静态服务（全部返回 HTTP 200）。

# ROADMAP

## 当前阶段

本地已完成开发、真实数据拉取与静态站点校验；待关联 GitHub 仓库、配置 GCP 只读采集凭证并启用 GitHub Pages。

## 已完成

- 初始化项目结构（`.gitignore`、`.env.example`、`README.md`）。
- 实现零第三方依赖的 GCP Cloud Monitoring 采集脚本 `scripts/collect.py`，并通过 `py_compile` 校验。
- 实现定时采集工作流 `.github/workflows/collect.yml`（每 2 小时自动触发，支持手动触发）。
- 实现响应式静态观测面板（`index.html`、`assets/style.css`、`assets/app.js`），支持总量进度条、分节点 50 GiB 红线监控、速率与月末预测、月份切换与深/浅色模式，并通过 `node --check` 校验。
- 拉取 `2026-11` 真实出站快照至 `data/2026-11.json` 与 `data/index.json`，完成敏感信息零泄漏扫描与本地 HTTP 200 静态访问验证。

## 待验证

- GitHub Actions 线上定时采集与自动提交工作流。
- GitHub Pages 线上页面访问与移动端展示效果。

## 待办

- 使用当前 Google 账号在浏览器登录 GitHub，新建公开仓库。
- 在 GCP 创建仅含 `roles/monitoring.viewer` 权限的只读 Service Account，并配置 GitHub Actions Secrets。
- 推送本地仓库至 GitHub，开启 GitHub Pages 并验证首次 Actions 采集成功。

## 最近验证

- 2026-11-30：完成 `py_compile`、`node --check`、`scripts/collect.py` 真实数据拉取（`2026-11` 总出站 `0.1474 GiB`）、隐私字段扫描及本地 HTTP 静态服务（`/`、`assets/style.css`、`assets/app.js`、`data/index.json`、`data/2026-11.json` 均返回 HTTP 200）。

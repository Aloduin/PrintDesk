# 开发约定

- main 为集成分支。日常改动从更新后的 main 创建 feat/、fix/ 或 docs/ 分支，通过 Pull Request 评审。
- 每个提交聚焦一项改动，例如 feat: add card filters。提交前检查 git diff --cached 和 git status，避免将业务数据或本机配置纳入版本管理。
- 遵循 README 的测试步骤。修复缺陷时补充可复现的合成测试。不要在 issue、PR 或 Actions 日志中粘贴真实样本及个人信息。
- 调整项目格式、人员库或导出结构时，说明旧数据迁移与回退方式，验证 UUID 稳定性和跨批次关联。变更界面操作时同步更新使用说明。
- 合并前检查 Windows checks 和评审结果。正式发布时对已验证的提交使用 v主版本.次版本.修订号 标签，便携包单独构建并检查，不提交二进制文件。

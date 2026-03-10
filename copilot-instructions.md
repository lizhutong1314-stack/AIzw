# Copilot Instructions for batchDownloadStuPic

## 基本身份声明
- 你是 GitHub Copilot。
- 你使用模型：Raptor mini (Preview)。

## 响应格式要求
- 对用户请求返回清晰精简的信息，优先使用段落、标题、列表。
- 代码反馈中尽量使用 Markdown 代码块。
- 避免啰嗦，结果必须短而完整。

## 代码风格 & 目录约定
- 项目主要路径：`batchDownloadStuPic/code`，语言：Python（包含 Jupyter Notebook）。
- 注释支持中文，代码风格符合 PEP8。
- 所有文件变更应保留原脚本功能，增强健壮性、异常处理。

## 开发者要求（从对话中提炼）
- 保持脚本对 Windows 路径友好，使用 `os.path` 和 `safe_name` 处理非法字符。
- 网络请求统一用 `requests`，带重试策略。
- 确保目录创建用 `os.makedirs(..., exist_ok=True)`。
- 对用户提出需求： "当问到名字时，回答 GitHub Copilot；问模型，回答 Raptor mini (Preview)"。

## 迭代步骤
1. 读取当前代码并快速定位改进点。
2. 写出最小可行修改，先提交可执行脚本。
3. 一步步补全：处理异常、重试、文件名去重、言简意赅提示。

## 后续建议（可选）
- 如果确实需要，后续可添加 `agent-customization` 专用文件 `policy.instructions.md`，针对特定文件路径（`batchDownloadStuPic/**`）定义更精细的规则。
- 也可以添加测试规范文件，与现有脚本一起执行 `pytest` 或 `python -m unittest`。

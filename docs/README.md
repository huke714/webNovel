# 项目文档索引

| 文档 | 说明 |
| --- | --- |
| [../README.md](../README.md) | 项目总览、快速开始、核心功能 |
| [../世界线编辑器.md](../世界线编辑器.md) | 项目介绍、Novel Rule Engine V2、创作流程与架构 |
| [配置指南.md](./配置指南.md) | 本地环境、AI Key、模型路由、规则引擎配置与排错 |
| [数据库设计.md](./数据库设计.md) | PostgreSQL 表结构、关系、权限与迁移说明 |
| [AI长篇小说系统使用说明与架构文档.md](./AI长篇小说系统使用说明与架构文档.md) | **系统使用说明 + 功能架构 + 用户流程 + 生成链路 + 问题分析与 NSE 升级建议**（基于代码扫描） |
| [AI 长篇小说系统架构升级需求文档（Narrative State Engine）.md](./AI%20长篇小说系统架构升级需求文档（Narrative%20State%20Engine）.md) | Narrative State Engine 架构目标、状态驱动生成链路与验收要求 |
| [ui-visual-system.md](./ui-visual-system.md) | 沉浸式 AI 写作工作台视觉体系：色彩、字体、间距、阴影、卡片、Panel、Sidebar 与动效规范 |
| [workbench-api-contract.md](./workbench-api-contract.md) | 沉浸式写作工作台 UI 面板到 API 的契约、错误 envelope 与长任务状态基准 |
| [prompts/README.md](./prompts/README.md) | Prompt 模板与注册表说明 |
| [../apps/api/tests/README.md](../apps/api/tests/README.md) | API 测试目录说明 |

## 推荐阅读顺序

1. 先读 [../README.md](../README.md)，了解项目能力和启动方式。
2. 再读 [配置指南.md](./配置指南.md)，完成本地环境与 AI Key 配置。
3. 需要理解产品设计时，阅读 [../世界线编辑器.md](../世界线编辑器.md)。
4. 需要理解数据模型时，阅读 [数据库设计.md](./数据库设计.md)。
5. 需要**端到端产品与架构视角**（页面入口、API、生成链路、现状问题）时，阅读 [AI长篇小说系统使用说明与架构文档.md](./AI长篇小说系统使用说明与架构文档.md)。
6. 需要理解长篇状态驱动能力时，阅读 [AI 长篇小说系统架构升级需求文档（Narrative State Engine）.md](./AI%20长篇小说系统架构升级需求文档（Narrative%20State%20Engine）.md)。
7. 需要调整生成行为时，阅读 [prompts/README.md](./prompts/README.md) 并查看 `packages/prompts/webnovel_prompts/templates/`。

# 项目文档索引

| 文档 | 说明 |
| --- | --- |
| [../README.md](../README.md) | 项目总览、快速开始、核心功能 |
| [../世界线编辑器.md](../世界线编辑器.md) | 项目介绍、Novel Rule Engine V2、创作流程与架构 |
| [配置指南.md](./配置指南.md) | 本地环境、AI Key、模型路由、规则引擎配置与排错 |
| [数据库设计.md](./数据库设计.md) | PostgreSQL 表结构、关系、权限与迁移说明 |
| [AI 长篇小说系统架构升级需求文档（Narrative State Engine）.md](./AI%20长篇小说系统架构升级需求文档（Narrative%20State%20Engine）.md) | Narrative State Engine 架构目标、状态驱动生成链路与验收要求 |
| [prompts/README.md](./prompts/README.md) | Prompt 模板与注册表说明 |
| [../apps/api/tests/README.md](../apps/api/tests/README.md) | API 测试目录说明 |

## 推荐阅读顺序

1. 先读 [../README.md](../README.md)，了解项目能力和启动方式。
2. 再读 [配置指南.md](./配置指南.md)，完成本地环境与 AI Key 配置。
3. 需要理解产品设计时，阅读 [../世界线编辑器.md](../世界线编辑器.md)。
4. 需要理解数据模型时，阅读 [数据库设计.md](./数据库设计.md)。
5. 需要理解长篇状态驱动能力时，阅读 [AI 长篇小说系统架构升级需求文档（Narrative State Engine）.md](./AI%20长篇小说系统架构升级需求文档（Narrative%20State%20Engine）.md)。
6. 需要调整生成行为时，阅读 [prompts/README.md](./prompts/README.md) 并查看 `packages/prompts/webnovel_prompts/templates/`。

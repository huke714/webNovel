# 世界线编辑器

世界线编辑器是一套面向长篇网文创作的 AI 写作与世界线管理工作台。项目不再依赖单次固定 Prompt 直接生成正文，而是通过 **Novel Rule Engine V2（小说规则引擎）** 管理题材、平台、节奏、爽点、章节推进卡与生成后检查修正，让 AI 生成过程更可控、更适合长篇连载。

当前项目采用 Monorepo：

- 前端：Next.js 14 + React + Tiptap
- 后端：FastAPI + SQLAlchemy Async
- 异步任务：Celery
- 存储：PostgreSQL + Redis + ChromaDB
- 模型层：统一 Model Router，支持 DeepSeek / OpenAI / Qwen / MiMo / 本地 vLLM
- Prompt：Jinja2 模板集中管理

## 核心能力

- **小说规则引擎 V2**：按题材和平台生成 `NovelConfig`，控制节奏、冲突、爽点、钩子、禁用项与章节字数。
- **章节推进卡**：每章都有核心事件、冲突、收益、爽点、结尾钩子和规则标签，避免大纲直接扩写成水文。
- **阶段大纲与章节占位**：先拆阶段，再生成章节结构，适合长篇连载规划。
- **逐章正文生成**：正文基于章节卡、人物名册、世界观、伏笔、近期摘要和长程记忆生成。
- **节奏检查与自动修正**：检测缺少推进、缺少冲突、弱钩子、爽点不足、环境/心理描写过量等问题，并支持一键修节奏。
- **连贯性检查与修订**：对照人物、世界观和前文摘要，自动发现姓名、关系、场景重复等问题。
- **全书规则分析**：统计已写章节的节奏通过率、严重问题、未检查章节和规则版本差异。
- **导出与训练**：支持 TXT / Markdown / Word 导出、训练样本构建、风格提取与模型版本管理。

## 快捷入口

| 入口 | 地址 |
| --- | --- |
| 前端首页 | http://localhost:4440 |
| 书架 | http://localhost:4440/dashboard |
| AI 接入设置 | http://localhost:4440/settings/ai |
| API 文档 | http://localhost:4441/docs |
| API 健康检查 | http://localhost:4441/health |

完整本地配置、环境变量和排错说明见 [docs/配置指南.md](docs/配置指南.md)。

## 目录结构

```text
apps/web/                    Next.js 前端
apps/api/                    FastAPI 主服务
apps/worker/                 Celery 任务
packages/shared/             Pydantic schema 与常量
packages/shared-ts/          前端共享 TypeScript 类型
packages/prompts/            Jinja2 Prompt 模板
packages/model-router/       统一模型路由层
infra/docker/                Docker Compose 基础设施
docs/                        项目文档
scripts/                     本地启动、安装与工具脚本
```

## 快速开始（Windows / PowerShell）

```powershell
cd f:\webNovel

copy .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY / OPENAI_API_KEY / QWEN_API_KEY 等任一模型 Key

py -3.11 -m pip install -r requirements-full.txt
npm install

.\scripts\configure-docker-mirror.ps1
cd infra\docker
docker compose up -d postgres redis chroma

cd ..\..\apps\api
$env:DATABASE_URL_SYNC = "postgresql://webnovel:webnovel@localhost:5432/webnovel"
$env:PYTHONPATH = "f:\webNovel\packages\shared;f:\webNovel\packages\prompts;f:\webNovel\packages\model-router;f:\webNovel\apps\api"
py -3.11 -m alembic upgrade head
py -3.11 scripts\seed.py
```

日常启动：

```powershell
f:\webNovel\scripts\run_api.ps1      # 终端 1
f:\webNovel\scripts\run_worker.ps1   # 终端 2，可选

cd f:\webNovel
npm run dev:web                      # 终端 3
```

## 推荐创作流程

1. 在书架中新建书籍，填写类型、梗概和目标字数。
2. 到「设置」页生成或调整小说规则引擎配置。
3. 到「大纲」页学习叙事逻辑、拆分阶段、创建章节占位。
4. 在目录中编辑章节推进卡：核心事件、冲突、收益、钩子、禁用项。
5. 到「写作」页逐章生成正文。
6. 使用节奏检查、连贯性检查、一键修节奏和一键修订。
7. 在「大纲」页查看全书规则分析，定位未检查或节奏异常章节。
8. 导出正文或继续进行风格提取、训练数据构建。

## 常用验证命令

```powershell
py -3.11 -m unittest apps.api.tests.test_novel_rule_engine apps.api.tests.test_pace_engine apps.api.tests.test_pace_service apps.api.tests.test_outline_chapter_card apps.api.tests.test_prompt_registry
npm run build:web
```

## 相关文档

| 文档 | 说明 |
| --- | --- |
| [世界线编辑器.md](世界线编辑器.md) | 项目介绍与功能说明 |
| [docs/配置指南.md](docs/配置指南.md) | 本地环境、AI Key、模型路由和排错 |
| [docs/README.md](docs/README.md) | 文档索引 |
| [docs/prompts/README.md](docs/prompts/README.md) | Prompt 模板说明 |

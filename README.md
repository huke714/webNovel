<<<<<<< HEAD
# AI 网文小说生成器

基于 PRD 的 Monorepo：Next.js 前端 + FastAPI 后端 + Celery 异步任务 + PostgreSQL/ChromaDB。

**本地配置与访问链接** → [docs/配置指南.md](docs/配置指南.md)

| 快捷入口 | 地址 |
|----------|------|
| 前端 | http://localhost:3000 |
| AI 接入设置 | http://localhost:3000/settings/ai |
| API 文档 | http://localhost:8000/docs |

## 结构

```
apps/web/          Next.js 14 前端
apps/api/          FastAPI 主服务
apps/worker/       Celery 任务（训练、导出、批量评估）
packages/shared/   Pydantic 模型与常量
packages/prompts/  Jinja2 提示词模板
packages/model-router/  统一 LLM 路由层
infra/docker/      Docker Compose
```

## 快速开始

```powershell
copy .env.example .env
# 编辑 .env 填入 DEEPSEEK_API_KEY，详见 docs/配置指南.md

py -3.11 -m pip install -r requirements-full.txt
npm install

.\scripts\configure-docker-mirror.ps1
cd infra\docker && docker compose up -d postgres redis chroma

# 迁移见 docs/配置指南.md 第三节

.\scripts\run_api.ps1      # 终端 1
.\scripts\run_worker.ps1   # 终端 2（可选）
npm run dev:web            # 终端 3
```

完整步骤、环境变量表与排错见 **[docs/配置指南.md](docs/配置指南.md)**。
=======
# webNovel
webNovel
>>>>>>> ab8d75e5c05233ad3ed28deea1b727b9b2430371

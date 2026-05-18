# 提示词模板

模板源码位于 `packages/prompts/webnovel_prompts/templates/`。

| 模板 | 用途 |
|------|------|
| `chapter_generate.j2` | 章节生成主 prompt |
| `quality_eval.j2` | 七维质量评估 |
| `consistency_check.j2` | 连贯性二次检查 |
| `polish.j2` | L1-L4 润色 |
| `training_data_gen.j2` | 微调数据工厂 |
| `style_extract.j2` | 风格卡提取 |
| `world_generate.j2` | 世界观生成 |

通过 `webnovel_prompts.render_template(name, **ctx)` 调用。

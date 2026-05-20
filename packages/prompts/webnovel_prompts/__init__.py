from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from webnovel_prompts.registry import PromptTemplate, resolve_template_name

_TEMPLATES_DIR = Path(__file__).parent / "templates"
_env = Environment(
    loader=FileSystemLoader(_TEMPLATES_DIR),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
    auto_reload=True,
)


def render_template(name: str | PromptTemplate, **kwargs) -> str:
    try:
        template_name = resolve_template_name(name)
        return _env.get_template(template_name).render(**kwargs)
    except Exception as e:
        raise RuntimeError(f"模板 {name} 渲染失败: {e}") from e

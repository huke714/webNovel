"""小米 MiMo API Key 格式校验与错误信息友好化."""

from __future__ import annotations

# 用户常误粘贴控制台英文提示，而非真实 Key
_MIMO_PASTED_NOTICE_MARKERS = (
    "only visible and copyable",
    "please save it carefully",
    "codingtools",
    "subscription suspension",
    "api key being banned",
)

# MiMo Key 一般为较长 token，通常无空格（误粘贴说明文字会含大量空格）
_MIN_KEY_LEN = 8
_MAX_KEY_LEN = 512


def looks_like_mimo_notice_text(value: str) -> bool:
    text = (value or "").strip().lower()
    if not text:
        return False
    if any(m in text for m in _MIMO_PASTED_NOTICE_MARKERS):
        return True
    if len(text) > 80 and " " in text and text.count(" ") >= 5:
        return True
    return False


def validate_mimo_api_key(value: str) -> None:
    """保存或调用前校验；不通过则抛出 ValueError。"""
    key = (value or "").strip()
    if not key:
        return
    if looks_like_mimo_notice_text(key):
        raise ValueError(
            "您粘贴的内容不是 MiMo API Key，而是控制台页面的英文提示文案。"
            "请到 https://mimo-v2.com/settings/api-keys 创建密钥，"
            "仅复制密钥本身（创建时显示一次的那串字符）。"
            "本应用需使用 MiMo API 开放平台密钥，不能使用仅限 Coding 工具套餐的 Key。"
        )
    if len(key) < _MIN_KEY_LEN:
        raise ValueError("MiMo API Key 过短，请检查是否复制完整。")
    if len(key) > _MAX_KEY_LEN:
        raise ValueError("MiMo API Key 过长，请勿粘贴整段说明或多余内容。")


def friendly_mimo_api_error(raw: str) -> str:
    """将上游英文错误转为可操作的中文说明。"""
    text = (raw or "").strip()
    lower = text.lower()
    if not text:
        return "小米 MiMo 连接失败，请检查 API Key 与网络。"
    if looks_like_mimo_notice_text(text):
        return (
            "请求被拒绝：当前使用的不是有效的 MiMo API Key。"
            "请到 https://mimo-v2.com/settings/api-keys 重新创建并粘贴密钥本身；"
            "勿将控制台提示英文说明当作 Key。"
        )
    if "codingtools" in lower or "coding tools" in lower:
        return (
            "该 Key 可能来自「仅限 Coding 工具」套餐，不能用于本应用。"
            "请在 MiMo API 控制台 (mimo-v2.com) 创建通用 API Key。"
        )
    if "401" in text or "invalid" in lower and "key" in lower:
        return f"API Key 无效或未授权。请在 mimo-v2.com 核对密钥是否已撤销或填错。详情：{text[:120]}"
    if "403" in lower or "forbidden" in lower:
        return f"访问被拒绝，请确认账户套餐与模型权限。详情：{text[:120]}"
    if "model" in lower and ("not found" in lower or "does not exist" in lower):
        return (
            "模型名称不被支持，可在 config/models.yaml 或环境变量中改用 "
            "mimo-v2-flash / mimo-v2-pro / mimo-v2.5 等。详情：" + text[:100]
        )
    return text

"""Escape user-authored text before embedding in f-strings."""


def escape_fstring(text: str) -> str:
    """Prevent `{name}` in user text from breaking f-string formatting."""
    return (text or "").replace("{", "{{").replace("}", "}}")

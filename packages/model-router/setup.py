from setuptools import setup

setup(
    name="webnovel-model-router",
    version="0.1.0",
    packages=["webnovel_model_router", "webnovel_model_router.providers"],
    install_requires=["httpx>=0.27", "pyyaml>=6.0", "openai>=1.30"],
    python_requires=">=3.11",
)

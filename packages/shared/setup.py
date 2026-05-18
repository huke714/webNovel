from setuptools import setup

setup(
    name="webnovel-shared",
    version="0.1.0",
    packages=["webnovel_shared"],
    package_dir={"webnovel_shared": "webnovel_shared"},
    install_requires=["pydantic>=2.5", "pydantic-settings>=2.1"],
    python_requires=">=3.11",
)

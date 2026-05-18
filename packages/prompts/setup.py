from setuptools import setup

setup(
    name="webnovel-prompts",
    version="0.1.0",
    packages=["webnovel_prompts"],
    package_dir={"webnovel_prompts": "webnovel_prompts"},
    package_data={"webnovel_prompts": ["templates/*.j2"]},
    include_package_data=True,
    install_requires=["jinja2>=3.1"],
    python_requires=">=3.11",
)

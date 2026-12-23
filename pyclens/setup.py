from setuptools import setup


setup(
    name="PycLens",
    version="0.1.0",
    description="PycLens empirical study tool for Python bytecode artifacts.",
    py_modules=[
        "analysis",
        "cli",
        "collectors",
        "scanner",
        "tool_analysis",
        "cpython_fuzz",
        "seed_extract",
        "source_repro",
        "crash_analysis",
        "decompiler_roundtrip",
    ],
    packages=["bytecode_exposure", "source_consistency"],
    package_data={"source_consistency": ["checks.sql"]},
    package_dir={"": "src"},
    entry_points={
        "console_scripts": [
            "pyclens=cli:main",
        ],
    },
    python_requires=">=3.10",
)

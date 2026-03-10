from setuptools import setup

setup(
    name="identityresolver",
    version="1.0.0",
    description="Cross-Platform Identity Linker for Financial Surveillance",
    long_description=open("README.md").read(),
    long_description_content_type="text/markdown",
    author="Logan Smith / Metaphy LLC",
    author_email="logan@metaphy.com",
    py_modules=["identityresolver"],
    python_requires=">=3.9",
    install_requires=[],
    extras_require={
        "image": ["Pillow>=10.0.0"],
    },
    entry_points={
        "console_scripts": [
            "identityresolver=identityresolver:main",
        ],
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
    ],
)

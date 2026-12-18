FROM ghcr.io/astral-sh/uv:0.11.3 AS uv

# Browsers and their system packages are included. Keep the version equal to playwright in pyproject.toml.
FROM mcr.microsoft.com/playwright/python:v1.66.0-noble
COPY --from=uv /uv /uvx /usr/local/bin/
# Outside the workspace, so it never mixes with a .venv on the host
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_PYTHON=3.14
RUN uv python install 3.14

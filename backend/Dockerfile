# Build context is the repository root (policies, modules and fixtures ship with the backend).
FROM openpolicyagent/opa:1.23.0-static AS opa

FROM python:3.13.18-slim-bookworm AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PIP_NO_CACHE_DIR=1
RUN pip install uv==0.13.10
WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project --python-preference system

FROM python:3.13.18-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/srv/backend/.venv/bin:$PATH"
# Pick up Debian security fixes newer than the base image. pip is removed: it is not needed at runtime
# and its vendored libraries (urllib3, msgpack, pkg_resources) are what image scanners flag.
# hadolint ignore=DL3005
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && /usr/local/bin/python -m pip uninstall -y pip \
    && useradd --system --uid 10001 --no-create-home cloudpilot
COPY --from=opa /opa /usr/local/bin/opa
COPY --from=build /srv/backend/.venv /srv/backend/.venv
COPY backend/app /srv/backend/app
COPY policies/rego /srv/policies/rego
COPY infra/terraform/modules /srv/infra/terraform/modules
COPY examples/terraform-plans /srv/examples/terraform-plans
WORKDIR /srv/backend
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=2).status == 200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

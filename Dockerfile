# Runner image for the hosted submission (deploy/cloudflare) and for a one-command local run.
#   docker build -t hangar-scan .
#   docker run --rm -p 8080:8080 hangar-scan          # upload page on http://localhost:8080
# Needs the published hangar map at .local/site/assets/Hangar_model.stl in the build context.
FROM python:3.12-slim-bookworm
RUN pip install --no-cache-dir uv==0.13.16
RUN --mount=type=cache,target=/var/lib/apt/lists apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libgl1 libegl1 libglib2.0-0 libusb-1.0-0
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src/ src/
# Editable install from a checkout layout: pipelines find config/ and tools/ beside src/.
RUN uv sync --locked --no-dev --no-cache --no-python-downloads
COPY config/ config/
COPY tools/ tools/
COPY .local/site/assets/Hangar_model.stl .local/site/assets/Hangar_model.stl
ENV PATH="/app/.venv/bin:$PATH" HANGAR_MAP=/app/.local/site/assets/Hangar_model.stl \
    PYTHONUNBUFFERED=1
RUN mkdir -p /data && chown nobody /data
USER nobody
# Build-time smoke: a 2 m box runs through validate, pipeline, Judge and package.
RUN python -c "import trimesh; trimesh.creation.box((2, 2, 2)).apply_translation((5, 3, 1)).export('/tmp/box.stl')" \
    && (python -m hangar.service run /tmp/box.stl --out /tmp/smoke || (cat /tmp/smoke/out/run.log; exit 1)) \
    && rm -rf /tmp/smoke /tmp/box.stl
EXPOSE 8080
CMD ["python", "-m", "hangar.service", "serve", "--host", "0.0.0.0", "--port", "8080", "--root", "/data/jobs"]

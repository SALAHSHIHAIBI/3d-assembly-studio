# Headless Assembly Studio pipeline in a Linux container.
# Same results on any machine; useful for batch runs or if a local install misbehaves.
#
#   docker build --platform linux/amd64 -t assembly-studio -f docker/Dockerfile .
#   docker run --rm --platform linux/amd64 -v "$PWD/projects:/studio/projects" assembly-studio build <name>
#
# Blender-as-a-library (bpy) ships Linux wheels for x86_64 only. On Apple Silicon Macs this runs
# under emulation: converting and planning work (~10 s), but RENDERING IS TOO SLOW TO BE USEFUL
# there (tested: no image after 10 min). Use the native install on a Mac. On an x86 Windows/Linux
# PC the container runs natively (CPU rendering with Cycles; untested so far).
FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libegl-mesa0 libgl1-mesa-dri libgles2 \
        libx11-6 libxrender1 libxi6 libxkbcommon0 libsm6 libxext6 libxxf86vm1 libxfixes3 \
        libgomp1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy \
    # No GPU in the container: render with Cycles on the CPU.
    ASM_RENDER=cycles

WORKDIR /studio
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
COPY pipeline ./pipeline
COPY viewer ./viewer
COPY samples ./samples

ENTRYPOINT ["uv", "run", "--frozen", "python", "pipeline/cli.py"]
CMD ["doctor"]

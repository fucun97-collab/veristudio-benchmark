# VeriStudio Phase-0 CPU-Only Linux Evaluation Container (<2 GB compressed)
# Zero proprietary OS binaries, zero external GPU diffusion weights.
# Standard open-source Linux binaries (Krita, FFmpeg, FluidSynth) are invoked strictly as
# isolated subprocesses by MIT-licensed Python verification code.
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    QT_QPA_PLATFORM=xcb \
    LC_ALL=C.UTF-8 \
    LANG=C.UTF-8

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    xvfb \
    xauth \
    ffmpeg \
    krita \
    fluidsynth \
    fluid-soundfont-gm \
    fonts-dejavu-core \
    fontconfig \
    libgl1 \
    libegl1 \
    libgl1-mesa-dri \
    libglib2.0-0 \
    libxrender1 \
    libxi6 \
    libxkbcommon-x11-0 \
    libdbus-1-3 \
    && fc-cache -f \
    && rm -rf /var/lib/apt/lists/*

# Pin Krita to deterministic software rendering (OpenGL disabled)
RUN mkdir -p /root/.config \
    && printf "[General]\nuseOpenGL=false\n\n[OpenGL]\nuseOpenGL=false\n" > /root/.config/kritarc

WORKDIR /app
COPY requirements.txt pyproject.toml ./
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

ENV PATH="/opt/venv/bin:${PATH}"

COPY LICENSE README.md METHODOLOGY.md ./
COPY data ./data
COPY prompts ./prompts
COPY veristudio ./veristudio
COPY tests ./tests

RUN pip install --no-cache-dir --no-deps -e .

# Default verification gate: full unit + live Krita/FFmpeg tests + smoke + 16x10 calibration
CMD ["sh", "-c", "python -m unittest discover -s tests -v && veristudio run-smoke && veristudio calibrate"]

# The desk as a container, e.g. a Hugging Face Space (Docker SDK) or any small host. See desk/README.md.
# It builds from the public repository (no secrets in the image); the queue token is a runtime secret (GITHUB_TOKEN).
#   docker build -t newspaper-desk desk/   &&   docker run -p 7860:7860 -e GITHUB_TOKEN=... -e PUBLIC_URL=... newspaper-desk
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pillow huggingface_hub

# Hugging Face Spaces run the container as uid 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PYTHONUNBUFFERED=1 PORT=7860 TRUST_PROXY=1 DESK_DATA=/home/user/desk-data

# Only the code the desk runs: scripts/ (queue.py, the feeder, pre-location, zoom fetching, the validator),
# work/types (instructions) and desk/. queue.py pulls main before each claim, so rule changes reach the desk.
ARG REPO=https://github.com/captgouda24/Newspaper-scans.git
ARG REF=main
RUN git clone --depth 1 --branch "$REF" --filter=blob:none --sparse "$REPO" /home/user/app \
    && cd /home/user/app && git sparse-checkout set scripts work/types desk

WORKDIR /home/user/app
EXPOSE 7860
CMD ["python3", "desk/server.py"]

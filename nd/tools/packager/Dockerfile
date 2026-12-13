# The container nd/server/tools/package_tasks.py (and the town index runs) use: Python with numpy and Pillow, tesseract,
# curl. The repository is mounted read-only at /repo, the coordinator's data folder at /data.
FROM ubuntu:24.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends tesseract-ocr tesseract-ocr-eng python3 python3-numpy python3-pil curl ca-certificates >/dev/null && rm -rf /var/lib/apt/lists/*

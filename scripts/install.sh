#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
python3 -m venv .venv
.venv/bin/python -m pip install . -c constraints.txt
.venv/bin/aethercircuit doctor
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  printf '%s\n' 'Video export requires FFmpeg: sudo apt install ffmpeg'
fi
printf '%s\n' 'Launch: .venv/bin/aethercircuit studio --workspace workspace'

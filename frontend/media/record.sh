#!/usr/bin/env bash
# Record the website's demo videos with VHS. See media/README.md.
#
# Uses a temporary CODELENS_HOME, so your own snapshots and settings are untouched,
# and the Go "shop" fixture from tests/eval/fixtures/go as the demo repository.
# Makes about three small paid OpenAI requests.
set -euo pipefail

for tool in vhs ttyd ffmpeg codelens; do
  command -v "$tool" >/dev/null || { echo "Missing $tool. See media/README.md." >&2; exit 1; }
done
: "${OPENAI_API_KEY:?Set OPENAI_API_KEY (it is read from the environment and never saved).}"
: "${OPENAI_MODEL:?Set OPENAI_MODEL to the model to record with, for example gpt-5.5.}"

cd "$(dirname "$0")/.."                       # frontend/
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

export CODELENS_HOME="$work/home"
export DEMO_REPO="$work/projects/shop"
mkdir -p "$work/projects"
cp -r ../tests/eval/fixtures/go "$DEMO_REPO"

codelens setup --provider openai --model "$OPENAI_MODEL" --output-tokens 8192 >/dev/null
SID=$(codelens open "$DEMO_REPO" --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["session_id"])')
export SID

echo "Generating the API section off-camera (one paid request)..."
codelens analyze "$SID" --section api >/dev/null

mkdir -p public/media
for tape in analyze ask; do
  echo "Recording $tape..."
  vhs "media/tapes/$tape.tape"
  # The poster is the last frame, showing the finished answer.
  ffmpeg -loglevel error -y -sseof -0.5 -i "public/media/$tape.mp4" -frames:v 1 "public/media/$tape.png"
done
ls -lh public/media
echo "Done. Rebuild the site: the Analyze and Ask demos appear once all three files of each exist."

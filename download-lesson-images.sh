#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
MEDIA_ROOT="$ROOT/public/media-assets"
GENERATED_DIR="$MEDIA_ROOT/generated-assets"
UPLOADED_DIR="$MEDIA_ROOT/uploaded-assets"
SIMULATED_DIR="$MEDIA_ROOT/simulated-assets"
DOWNLOAD_URL="https://drive.google.com/uc?id=12mH_x-832xuM1DV4AF1Xthg15EA-Ky1R"

if [[ $# -ne 0 ]]; then
  echo "Usage: ./download-lesson-images.sh" >&2
  exit 2
fi

for command_name in gdown unzip; do
  if ! command -v "$command_name" >/dev/null 2>&1; then
    echo "Missing required command: $command_name" >&2
    exit 1
  fi
done

mkdir -p -- "$GENERATED_DIR" "$UPLOADED_DIR" "$SIMULATED_DIR"

TEMP_DIRECTORY="$(mktemp -d)"
trap 'rm -rf -- "$TEMP_DIRECTORY"' EXIT
ARCHIVE="$TEMP_DIRECTORY/lesson-images.zip"
EXTRACT_DIRECTORY="$TEMP_DIRECTORY/extracted"

echo "Downloading lesson images..."
gdown "$DOWNLOAD_URL" -O "$ARCHIVE"

if [[ ! -s "$ARCHIVE" ]]; then
  echo "Downloaded archive is empty." >&2
  exit 1
fi

mkdir -p -- "$EXTRACT_DIRECTORY"
unzip -q "$ARCHIVE" -d "$EXTRACT_DIRECTORY"

IMAGE_COUNT=0
while IFS= read -r -d '' image; do
  mv -f -- "$image" "$GENERATED_DIR/"
  ((IMAGE_COUNT += 1))
done < <(find "$EXTRACT_DIRECTORY" -type f \
  \( -iname '*.avif' -o -iname '*.gif' -o -iname '*.jpeg' -o -iname '*.jpg' \
     -o -iname '*.png' -o -iname '*.svg' -o -iname '*.webp' \) \
  -print0)

if [[ $IMAGE_COUNT -eq 0 ]]; then
  echo "No image files found in the downloaded archive." >&2
  exit 1
fi

echo "Moved $IMAGE_COUNT image(s) into public/media-assets/generated-assets"

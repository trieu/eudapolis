
#!/usr/bin/env bash

set -Eeuo pipefail

# ==========================================
# CIVILIZATION EVOLUTION FRAMEWORK
# Pandoc PDF Builder
# ==========================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

INPUT="civilization_evolution_framework.md"
OUTPUT="civilization_evolution_framework.pdf"
HEADER="assets/header.tex"
ASSET_DIR="assets"

echo "=========================================="
echo "  CIVILIZATION FRAMEWORK PDF BUILDER"
echo "=========================================="

# 1. Check dependencies
for cmd in pandoc xelatex; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "ERROR: Missing dependency: $cmd"
        exit 1
    fi
done

# 2. Check input files
if [[ ! -f "$INPUT" ]]; then
    echo "ERROR: Markdown file not found: $INPUT"
    exit 1
fi

if [[ ! -f "$HEADER" ]]; then
    echo "ERROR: Header file not found: $HEADER"
    exit 1
fi

if [[ ! -d "$ASSET_DIR" ]]; then
    echo "ERROR: Asset directory not found: $ASSET_DIR"
    exit 1
fi

# 3. Check fonts
if ! fc-match "DejaVu Sans" | grep -q "DejaVuSans"; then
    echo "ERROR: DejaVu Sans font not installed."
    echo "Run: sudo apt install fonts-dejavu"
    exit 1
fi

# 4. Build PDF
echo ""
echo "[1/2] Generating PDF..."

pandoc "$INPUT" \
    -o "$OUTPUT" \
    --from markdown+yaml_metadata_block+pipe_tables+fenced_divs \
    --pdf-engine=xelatex \
    --toc \
    --toc-depth=3 \
    -V documentclass=article \
    -V classoption=a4paper \
    -V lang=vi \
    -V mainfont="DejaVu Sans" \
    -V sansfont="DejaVu Sans" \
    -V monofont="DejaVu Sans Mono" \
    -V fontsize=10.5pt \
    -V geometry:margin=22mm \
    -V linestretch=1.25 \
    -V colorlinks=true \
    -V linkcolor=NavyBlue \
    -V urlcolor=NavyBlue \
    -V secnumdepth=0 \
    -V toc-title="Table of Contents" \
    --syntax-highlighting=tango \
    --metadata=author:"Civilization Research" \
    --metadata=subject:"Civilization Evolution Framework" \
    --from=markdown+yaml_metadata_block+pipe_tables+fenced_divs+raw_tex \
    --include-in-header="$HEADER"

# 5. Verify output
if [[ ! -s "$OUTPUT" ]]; then
    echo "ERROR: PDF generation failed."
    exit 1
fi

echo ""
echo "[2/2] PDF generated successfully!"
echo ""
echo "Output:"
ls -lh "$OUTPUT"

echo ""
echo "=========================================="
echo "  BUILD COMPLETED"
echo "=========================================="

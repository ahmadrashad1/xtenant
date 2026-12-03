#!/usr/bin/env bash
# Build paper/main.pdf in an offline LaTeX container.
#
# Figures are regenerated first, so the PDF cannot contain a number that the
# committed results do not produce. The container has no network: a build
# that tried to fetch anything would fail rather than silently succeed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT

"$ROOT/.venv/bin/python" "$ROOT/tools/make_figures.py" >/dev/null
"$ROOT/.venv/bin/python" "$ROOT/tools/check_consistency.py"

cp -r "$ROOT/paper/." "$BUILD/"
podman run --rm --network none -v "$BUILD:/doc:Z" -w /doc \
    docker.io/texlive/texlive:latest bash -c '
        pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null
        bibtex main > bibtex.log
        pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null
        pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null'

if grep -qE "Citation .* undefined|Reference .* undefined" "$BUILD/main.log"; then
    echo "undefined citation or reference:" >&2
    grep -E "undefined" "$BUILD/main.log" >&2
    exit 1
fi
if grep -q "Warning--empty author" "$BUILD/bibtex.log"; then
    echo "a reference has no authors:" >&2
    grep "empty author" "$BUILD/bibtex.log" >&2
    exit 1
fi
cp "$BUILD/main.pdf" "$ROOT/paper/main.pdf"
echo "built paper/main.pdf"

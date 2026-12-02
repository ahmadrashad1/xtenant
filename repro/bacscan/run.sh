#!/usr/bin/env bash
# Clone and run the unmodified BACScan artifact against its ground-truth set.
#
# Never patches the artifact: it carries no licence (see README.md). Everything
# lands in .work/, which is gitignored, so no third-party code is committed.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$ROOT/.work/bacscan"
OUT="$ROOT/results/E1-bacscan-reproduction.csv"

if [ ! -d "$WORK" ]; then
    git clone --depth 1 https://github.com/LFYSec/BACScan "$WORK"
fi

cd "$WORK"
command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
uv sync
uv run playwright install chromium

echo "Elasticsearch must be reachable before scanning; see the artifact README."
echo "Subjects must each run in a container with no network egress."
echo
echo "After the run, record measurements in $OUT with columns:"
echo "  set,metric,published,measured,delta,explanation"
echo "Leave 'explanation' non-empty for any delta over 2 points."

#!/bin/bash
# Compare the size of the backend's installed dependencies, first version vs now.
# Needs uv and Python 3.11. Uses the CPU build of PyTorch, as the old Dockerfile did.
set -e
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git show 342d645:requirements.txt > "$work/before.txt"
cp requirements.txt "$work/after.txt"
for version in before after; do uv venv -q -p 3.11 "$work/$version"; done
uv pip install -q -p "$work/before/bin/python" --index-url https://download.pytorch.org/whl/cpu torch ||
    uv pip install -q -p "$work/before/bin/python" torch==2.7.1
for version in before after; do
    # Each folder is measured on its own: uv shares files between them, and du counts those once per run
    uv pip install -q -p "$work/$version/bin/python" -r "$work/$version.txt"
    echo "$version: $(du -sm "$work/$version/lib" | cut -f1) MB, $(ls "$work/$version"/lib/python3.11/site-packages | grep -c dist-info) packages"
done

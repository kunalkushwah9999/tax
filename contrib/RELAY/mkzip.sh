#!/bin/sh
# Build the relay deliverables from the committed tree. Usage: sh contrib/RELAY/mkzip.sh OUTDIR CHECKPOINT
# Makes OUTDIR/TAXDESK_RELAY_<CHECKPOINT>.zip (tree + read-me, no .git) and a .bundle of main..HEAD.
set -e
out="$1"; tag="$2"; top=$(git rev-parse --show-toplevel); cd "$top"
name="TAXDESK_RELAY_$tag"; mkdir -p "$out"; tmp=$(mktemp -d)
git archive --format=zip --prefix=tax-main/ -o "$out/$name.zip" HEAD
cp contrib/RELAY/HANDOFF_LATEST.md "$tmp/00_READ_ME_FIRST.txt"
(cd "$tmp" && zip -q "$out/$name.zip" 00_READ_ME_FIRST.txt)
git bundle create "$out/$name.bundle" origin/main..HEAD >/dev/null 2>&1 || git bundle create "$out/$name.bundle" main..HEAD >/dev/null
rm -rf "$tmp"; echo "built $name"

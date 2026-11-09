#!/bin/sh
# Point this repo at scripts/git-hooks (idempotent).
set -eu

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"

git config core.hooksPath scripts/git-hooks
printf 'Set git core.hooksPath to scripts/git-hooks (repo: %s)\n' "$ROOT"

#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd "$(dirname "$0")/.." && pwd)"
build_dir="$project_dir/dist"

mkdir -p "$build_dir/client/assets" "$build_dir/server"
cp "$project_dir/index.html" "$build_dir/client/index.html"
cp -R "$project_dir/assets"/. "$build_dir/client/assets"/
cp "$project_dir/worker/index.js" "$build_dir/server/index.js"

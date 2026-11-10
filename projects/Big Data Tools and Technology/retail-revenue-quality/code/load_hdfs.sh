#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
hdfs_target="${HDFS_TARGET:-/user/$USER/retail_rebuilt}"
hdfs dfs -mkdir -p "$hdfs_target"
hdfs dfs -put -f "$project_dir/data/lines.csv" "$hdfs_target/lines.csv"
hdfs dfs -ls "$hdfs_target/lines.csv"
# Validate the remote bytes, not physical newline counts (CSV descriptions may contain newlines).
local_hash=$(sha256sum "$project_dir/data/lines.csv" | cut -d' ' -f1)
remote_hash=$(hdfs dfs -cat "$hdfs_target/lines.csv" | sha256sum | cut -d' ' -f1)
test "$local_hash" = "$remote_hash"
printf 'HDFS input checksum matches: %s\n' "$local_hash"
python3 - "$project_dir/results/hdfs_validation.json" "$local_hash" "$remote_hash" <<'PY'
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
Path(sys.argv[1]).write_text(json.dumps({
    'execution_utc': datetime.now(timezone.utc).isoformat(),
    'input_file': 'lines.csv',
    'local_sha256': sys.argv[2],
    'hdfs_sha256': sys.argv[3],
    'checks': 'PASS'
}, indent=2))
PY

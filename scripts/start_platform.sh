#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
make -C vendor/basic -j2
make -C vendor/strategy -j2
make -C vendor/smart -j2
make -C vendor/deep -j2
make -C vendor/speed -j2
exec python3 -m api.server --host 127.0.0.1 --port 8870

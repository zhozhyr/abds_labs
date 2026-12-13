#!/usr/bin/env bash
set -euo pipefail

# shellcheck disable=SC1091
source scripts/common.sh

make schema
make kafka-schema
scripts/gen.sh
scripts/load.sh

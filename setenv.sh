#!/usr/bin/env bash

PYCLENS_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYCLENS_ROOT

PYCLENS_PYLINGUAL_HOME="$PYCLENS_ROOT/data/rq2/envs/global-pylingual"
export PYCLENS_PYLINGUAL_HOME

export PATH="$PYCLENS_PYLINGUAL_HOME/bin:$PATH"

echo "PYCLENS_ROOT=$PYCLENS_ROOT"
echo "PYCLENS_PYLINGUAL_HOME=$PYCLENS_PYLINGUAL_HOME"
echo "pylingual=$(command -v pylingual || true)"

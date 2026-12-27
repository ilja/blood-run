#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export PATH="$HOME/.blood/bin:$HOME/.local/blood:/opt/homebrew/opt/lld@22/bin:/opt/homebrew/opt/llvm/bin:$PATH"
if [ -z "${BLOOD_WASM_LD:-}" ] && command -v wasm-ld >/dev/null 2>&1; then
    export BLOOD_WASM_LD="$(command -v wasm-ld)"
fi
blood build bloodrun --release --opt 3 --target wasm32-unknown-unknown --emit cdylib -o web/blood-run.wasm
echo "Built web/blood-run.wasm ($(du -h web/blood-run.wasm | awk '{print $1}'))"
echo "Serve with: python3 -m http.server 8080 --directory web"

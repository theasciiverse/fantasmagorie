#!/bin/sh
# Builds Fantasmagorie when needed and plays it. Options go to the program,
# for example: ./play.sh --from 60
set -e
cd "$(dirname "$0")"
# named even when it is this machine: static linking works only that way
host=$(rustc -vV | sed -n 's/^host: //p')
cargo build --release --quiet --target "$host"
exec "target/$host/release/fantasmagorie" "$@"

#!/bin/sh
# Records the 100x30 catalog preview, asciiverse/fantasmagorie.cast
# (hub/RECORDING.md): the card, the hand drawing the clown, a cut (the right
# key, eleven times at once) to the bottle, the flower, the elephant and the
# house, a cut to the ride on the horse, and the end card. Needs asciinema 3.
#   asciiverse/record-preview.sh target/release/fantasmagorie [out.cast]
set -eu
binary=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "${2:-$here/fantasmagorie.cast}")
home=$(mktemp -d)
trap 'rm -rf "$home"' EXIT
mkdir "$home/bin" && cp "$binary" "$home/bin/fantasmagorie" && cp "$here/drive.py" "$home/"
right='\x1b[C'
two="$right$right"
five="$two$two$right"
cd "$home"  # nothing in the recording names a local path
HOME="$home" PATH="$home/bin:$PATH" USER=player LOGNAME=player \
TERM=xterm-256color COLORTERM=truecolor LANG=C.UTF-8 \
asciinema rec --headless --overwrite -q --window-size 100x30 --idle-time-limit 2 \
  --capture-env "TERM,COLORTERM,LANG" --title "Fantasmagorie" \
  --command "python3 -I drive.py '2.8: ,11.4:$five$five$right,33.2:$two$right,44:q' -- fantasmagorie" \
  "$home/raw.cast"
# up to where the program gives the screen back, so that it ends on the film
grep -v '1049l' "$home/raw.cast" > "$out"

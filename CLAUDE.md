# Fantasmagorie

Émile Cohl's film of 1908, traced into lines and played in the terminal in
Braille. Our own title, id `fantasmagorie`, kind `movie`. Rust, crossterm, MIT;
public repo theasciiverse/fantasmagorie, branch `main`. Job 6 of
`~/code/ASSIGNMENTS-2026-12-29-ideas.md`; David watched the early version on
2026-12-30 ("really nice tribute") and had it published.

**Settled:** the whole film, no scene cut, 16 film frames a second, silent.

## Layout

- `src/main.rs`: the options and all that belongs to this film (`TITLE`)
- `src/player.rs`: cards, keys, the loop; knows no particular film
- `src/film.rs`: reads `film/fantasmagorie.lines` (the format is described there)
- `src/canvas.rs`: lines and tones as Braille dots; `src/letters.rs`: the lettering
- `src/screen.rs`: colors, output of what changed, signals, and `watch`, which ends
  the program when its terminal is closed (crossterm would read it for ever)
- `tools/`: `deblend.py` and `trace.py` made the film file from a video;
  `try.py` tries keys, signals and load on Linux; `screenshots.py`, `picture.py`
- `asciiverse/`: catalog drafts, preview, `play-check.py` (every system)

## Rules

- [SOURCE.md](SOURCE.md) says where the film is from. Keep its facts exact: the
  page of the traced copy states no rights. Never commit a video.
- "Often called the first cartoon", never "the first".
- No em or en dashes. Commit as `David <sandquist@gmail.com>`.
- `--colours` works beside `--colors`; the code says colour, texts say color.

## Test

    cargo test --release
    python3 asciiverse/play-check.py target/release/fantasmagorie   # pyte, ptyprocess

## Release

Version in `Cargo.toml`, tag `vX.Y.Z`, push it: `release.yml` checks, builds and
tries it on six systems. Then
`gh workflow run smoke.yml -R theasciiverse/fantasmagorie -f tag=vX.Y.Z`.
Linux is static musl. Preview: `asciiverse/record-preview.sh PROGRAM`. The drafts
go to hub's `catalog/`, the cast to its `site/casts/`.

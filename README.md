# Fantasmagorie

Émile Cohl's cartoon of 1908, often called the first, played in the terminal.
A hand draws a clown, and for a minute and a half everything he meets turns
into something else: a hat into a balloon, a bottle into a flower, a flower into
an elephant.

Every drawing was traced from the film into lines, so the picture is sharp in
any window, from 80 by 24 characters up.

This is an early version.

![The lady with the hat](screenshots/2-hat-100x30.png)

## Start

    ./play.sh

It needs Rust to build; the program itself is one file with the film inside.

| Key | |
| --- | --- |
| space | pause |
| , and . | one drawing back or on |
| left, right | five seconds |
| r | restart |
| + and - | speed |
| ? | where we are |
| q | quit |

Full colour is used when the terminal reports it, otherwise 256 colours, and
with `NO_COLOR` the terminal's own two. `--help` lists the options. `RUST_LOG=debug`
writes a log to standard error. There is no sound.

## Speed

16 film frames a second, close to the usual speed of 1908; the whole film then
lasts 1:46. The holds are the film's own: in the theatre and up to the man on
the chair nearly every film frame is a new drawing, after that most drawings
stay for two frames, some for three or more.

## How it was made

    tools/deblend.py   VIDEO FILM.npy --start 645 --end 3291 --crop 26,24,446,328
    tools/trace.py     FILM.npy tools/fantasmagorie.json film/fantasmagorie.lines
    tools/screenshots.py, tools/try.py

`deblend.py` solves the video, in which neighbouring film frames are mixed, back
into the 1,700 film frames. `trace.py` finds frames that show the same drawing,
puts them on top of each other to lose the dust, and follows the lines.
Both are for any film of lines; what is particular to this one is in
`tools/fantasmagorie.json` and `src/main.rs`.

Where the copy is from and why the film is free: [SOURCE.md](SOURCE.md).

## Credits

- Film: Émile Cohl, 1908
- Terminal version: Asciiverse
- License of the program: MIT

# Fantasmagorie

Émile Cohl's cartoon of 1908, often called the first, played in the terminal.
A hand draws a clown, and for a minute and a half everything he meets turns
into something else: a hat into a balloon, a bottle into a flower, a flower into
an elephant.

Every drawing was traced from the film into lines, so the picture is sharp in
any window, from 80 by 24 characters up.

![The clown on the elephant's trunk](screenshots/6-elephant-100x30.png)

## Play it

In the [Asciiverse](https://asciiverse.sh) launcher: `av install fantasmagorie`,
then `av play fantasmagorie`. Or take the archive for your system from the
[releases](https://github.com/theasciiverse/fantasmagorie/releases): the program
is one file with the film inside, for Linux, macOS and Windows.

From this repository, with Rust: `./play.sh`, or `cargo run --release`.

The lines are Braille characters, so the terminal's font needs those.

| Key | |
| --- | --- |
| space | pause and go on |
| , and . | one drawing back or on |
| left, right | five seconds |
| r | restart |
| + and - | speed |
| ? | where we are |
| q, Esc | quit |

24-bit color is used when the terminal reports it, otherwise 256 colors, and
with `NO_COLOR` the terminal's own two. `--help` lists the options. `RUST_LOG=debug`
writes a log to standard error; nothing is saved. The film is silent, and so is
this.

## Speed

16 film frames a second, close to the usual speed of 1908; the whole film then
lasts a minute and three quarters. The holds are the film's own: in the theatre and up to the man on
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

## The film is free, and so are the lines

Fantasmagorie is in the public domain. The lines traced from it
(`film/fantasmagorie.lines`) and the pictures in `screenshots/` are free too:
Asciiverse claims no rights in them, use them for anything you like. The
program that plays them is under the [MIT license](LICENSE).

## Credits

- Film: Émile Cohl, 1908
- Terminal version: Asciiverse
- License of the program: MIT; the crates it is built with are listed in the
  archives (`LICENSES-DEPENDENCIES.txt`)
- Written with Claude, an AI assistant, as the commits say

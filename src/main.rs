//! Émile Cohl's Fantasmagorie (1908), played in the terminal.

mod canvas;
mod film;
mod letters;
mod player;
mod screen;
#[cfg(test)]
mod tests;

use std::io::{IsTerminal, Write};
use std::process::ExitCode;

use player::{Player, Scene, Title};
use screen::{Colours, Painter};

static FILM: &[u8] = include_bytes!("../film/fantasmagorie.lines");

static TITLE: Title = Title {
    name: "FANTASMAGORIE",
    maker: "Émile Cohl",
    year: "1908",
    about: &["a cartoon, drawn line by line"],
    end: "FIN",
    credits: &[
        "Fantasmagorie",
        "drawn and filmed by Émile Cohl",
        "for the Société des Établissements L. Gaumont, Paris",
        "first shown 17 August 1908",
        "",
        "lines traced and played by Asciiverse, 2026",
    ],
    speed: 16.0,
    view: (2.0, 2.0, 444.0, 318.0),
};

const HELP: &str = "\
Fantasmagorie, Émile Cohl's cartoon of 1908, in the terminal

usage: fantasmagorie [options]

  --colors true|256|none    instead of what the terminal says it can do
  --speed N                 film frames a second, 4 to 48 (16)
  --from SECONDS            start there, without the opening card
  --still WHAT COLSxROWS    print one picture: a film frame, card or end
  --version, --help

keys: space pause, comma and period one drawing back and on, left and
right 5 seconds, r restart, + and - speed, ? where we are, q quit";

fn main() -> ExitCode {
    env_logger::init();
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            // not eprintln, which panics when the terminal is gone
            let _ = writeln!(std::io::stderr(), "fantasmagorie: {message}");
            ExitCode::FAILURE
        }
    }
}

fn run() -> Result<(), String> {
    let mut colours = Colours::found();
    let mut title = Title { ..TITLE };
    let (mut from, mut still) = (None, None);
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        let mut value = || args.next().ok_or(format!("{arg} needs a value"));
        match arg.as_str() {
            "--help" | "-h" => {
                println!("{HELP}");
                return Ok(());
            }
            "--version" | "-V" => {
                println!("fantasmagorie {}", env!("CARGO_PKG_VERSION"));
                return Ok(());
            }
            "--colours" | "--colors" => {
                colours = Colours::named(&value()?).ok_or("--colors is true, 256 or none")?;
            }
            "--speed" => {
                title.speed = value()?.parse().ok().filter(|v| (4.0..=48.0).contains(v)).ok_or("--speed is 4 to 48")?;
            }
            "--from" => {
                let seconds: f32 =
                    value()?.parse().ok().filter(|v| *v >= 0.0).ok_or("--from is a number of seconds")?;
                from = Some(seconds);
            }
            "--still" => {
                let what = value()?;
                let size = value()?;
                let (cols, rows) = size.split_once('x').ok_or("the size is like 100x30")?;
                let number =
                    |v: &str| v.parse().ok().filter(|v| (1..=1000).contains(v)).ok_or("the size is like 100x30");
                still = Some((what, number(cols)?, number(rows)?));
            }
            _ => return Err(format!("unknown option {arg}, see --help")),
        }
    }
    let film = film::Film::read(FILM).ok_or("the film inside this program is damaged")?;
    let last = film.frames.saturating_sub(1) as f32;
    let mut player = Player::new(&title, &film);
    if let Some((what, cols, rows)) = still {
        player.scene = match what.as_str() {
            "card" => Scene::Card(3.0),
            "end" => Scene::End(3.0),
            frame => {
                Scene::Film(frame.parse::<f32>().map_err(|_| "--still is a film frame, card or end")?.clamp(0.0, last))
            }
        };
        let mut canvas = canvas::Canvas::new(cols, rows);
        player.draw(&mut canvas);
        println!("{}", Painter::new(colours).paint(&canvas));
        return Ok(());
    }
    if let Some(seconds) = from {
        player.scene = Scene::Film((seconds * title.speed).min(last));
    }
    if !std::io::stdout().is_terminal() || !std::io::stdin().is_terminal() {
        return Err("needs a terminal to play in".into());
    }
    player.run(colours).map_err(|e| e.to_string())
}

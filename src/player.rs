//! Plays a film of lines: opening card, film, end card. Nothing in here knows
//! which film it is.

use std::io::{self, Write};
use std::time::{Duration, Instant};

use crossterm::event::{self, Event, KeyCode, KeyEventKind, KeyModifiers};
use crossterm::terminal;

use crate::canvas::{Canvas, Place};
use crate::film::Film;
use crate::letters;
use crate::screen::{Colours, Painter, Screen};

/// All that differs from film to film, besides the drawings.
pub struct Title {
    pub name: &'static str,
    pub maker: &'static str,
    pub year: &'static str,
    /// Smaller lines on the opening card.
    pub about: &'static [&'static str],
    /// The last word and what stands under it.
    pub end: &'static str,
    pub credits: &'static [&'static str],
    /// Film frames a second.
    pub speed: f32,
    /// The part of the picture that is shown: left, top, right, bottom.
    pub view: (f32, f32, f32, f32),
}

const KEYS: &str = "space pause   , . one drawing   \u{2190} \u{2192} 5 seconds   r restart   q quit";
const KEYS_SHORT: &str = "space  , .  \u{2190} \u{2192}  r  q";
const CARD: f32 = 5.0;
const CREDITS: f32 = 20.0;
const SLOWEST: f32 = 4.0;
const FASTEST: f32 = 48.0;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Scene {
    /// Seconds since it began.
    Card(f32),
    /// Film frame.
    Film(f32),
    End(f32),
}

pub struct Player<'a> {
    title: &'a Title,
    film: &'a Film,
    pub scene: Scene,
    speed: f32,
    paused: bool,
    /// Seconds the line with the keys or the speed stays up.
    note: f32,
}

impl<'a> Player<'a> {
    pub fn new(title: &'a Title, film: &'a Film) -> Self {
        Self { title, film, scene: Scene::Card(0.0), speed: title.speed, paused: false, note: 0.0 }
    }

    /// Time passes. False when the show is over.
    fn go_on(&mut self, seconds: f32) -> bool {
        self.note = (self.note - seconds).max(0.0);
        if self.paused {
            return true;
        }
        self.scene = match self.scene {
            Scene::Card(t) if t + seconds >= CARD => Scene::Film(0.0),
            Scene::Card(t) => Scene::Card(t + seconds),
            Scene::Film(f) if f + seconds * self.speed >= self.film.frames as f32 => Scene::End(0.0),
            Scene::Film(f) => Scene::Film(f + seconds * self.speed),
            Scene::End(t) if t + seconds >= CREDITS => return false,
            Scene::End(t) => Scene::End(t + seconds),
        };
        true
    }

    /// Seconds until the picture changes by itself.
    fn rest(&self) -> f32 {
        if self.paused {
            return 3600.0;
        }
        let beat = |t: f32| (1.0 - (t * 8.0).fract()) / 8.0;
        let picture = match self.scene {
            Scene::Card(t) if t < 1.6 => 0.03,
            Scene::Card(t) | Scene::End(t) => beat(t),
            Scene::Film(f) => {
                let at = self.film.at(f as u32);
                let next = self.film.starts[at] + self.film.drawings[at].hold;
                (next as f32 - f) / self.speed
            }
        };
        if self.note > 0.0 { picture.min(self.note) } else { picture }
    }

    /// One drawing on or back; a step stops the film.
    fn step(&mut self, by: isize) {
        self.paused = true;
        let last = self.film.drawings.len() as isize - 1;
        let now = match self.scene {
            Scene::Card(_) => -1,
            Scene::Film(f) => self.film.at(f as u32) as isize,
            Scene::End(_) => last + 1,
        };
        let to = (now + by).clamp(0, last);
        self.scene = Scene::Film(self.film.starts[to as usize] as f32);
    }

    fn jump(&mut self, seconds: f32) {
        let f = match self.scene {
            Scene::Card(_) => 0.0,
            Scene::Film(f) => f + seconds * self.title.speed,
            Scene::End(_) if seconds > 0.0 => return,
            Scene::End(_) => self.film.frames as f32 + seconds * self.title.speed,
        };
        self.scene = if f >= self.film.frames as f32 { Scene::End(0.0) } else { Scene::Film(f.max(0.0)) };
    }

    /// False to quit.
    fn key(&mut self, code: KeyCode, control: bool) -> bool {
        match code {
            KeyCode::Char('q') | KeyCode::Esc => return false,
            KeyCode::Char('c') if control => return false,
            KeyCode::Char(' ') | KeyCode::Enter => match self.scene {
                Scene::Card(_) => self.scene = Scene::Film(0.0),
                Scene::End(_) => self.scene = Scene::Card(0.0),
                Scene::Film(_) => self.paused = !self.paused,
            },
            KeyCode::Char('.') => self.step(1),
            KeyCode::Char(',') => self.step(-1),
            KeyCode::Right | KeyCode::Char('l') => self.jump(5.0),
            KeyCode::Left | KeyCode::Char('h') => self.jump(-5.0),
            KeyCode::Char('r') | KeyCode::Home => {
                self.scene = Scene::Card(0.0);
                self.paused = false;
            }
            KeyCode::Char('+' | '=') => self.pace(1.0),
            KeyCode::Char('-') => self.pace(-1.0),
            KeyCode::Char('?') => self.note = if self.note > 0.0 { 0.0 } else { 5.0 },
            _ => {}
        }
        true
    }

    fn pace(&mut self, by: f32) {
        self.speed = (self.speed + by).clamp(SLOWEST, FASTEST);
        self.note = 3.0;
    }

    pub fn draw(&self, canvas: &mut Canvas) {
        canvas.clear();
        if canvas.cols < 20 || canvas.rows < 8 {
            canvas.centred(canvas.rows / 2, "a larger window, please", 200);
            return;
        }
        let (w, h) = ((canvas.cols * 2) as f32, (canvas.rows * 4) as f32);
        match self.scene {
            Scene::Card(t) => {
                let area = (w * 0.1, h * 0.14, w * 0.9, h * 0.46);
                letters::word(canvas, self.title.name, area, t / 1.5, (t * 8.0) as u32);
                let row = canvas.rows * 11 / 20;
                canvas.centred(row, &format!("{}   {}", self.title.maker, self.title.year), 245);
                for (i, line) in self.title.about.iter().enumerate() {
                    canvas.centred(row + 2 + i, line, 150);
                }
                canvas.centred(canvas.rows - 2, if canvas.cols < 76 { KEYS_SHORT } else { KEYS }, 120);
            }
            Scene::Film(f) => {
                let at = self.film.at(f as u32);
                canvas.drawing(&self.film.drawings[at], Place::fit(canvas, self.title.view));
                self.status(canvas, f, at);
            }
            Scene::End(t) => {
                let lines = self.title.credits.len();
                let rows = canvas.rows.saturating_sub(lines + 4).max(4);
                let height = (rows as f32 * 4.0 * 0.5).min(h * 0.3);
                let middle = rows as f32 * 2.0 + 4.0;
                let area = (w * 0.3, middle - height / 2.0, w * 0.7, middle + height / 2.0);
                letters::word(canvas, self.title.end, area, t / 0.6, (t * 8.0) as u32);
                for (i, line) in self.title.credits.iter().enumerate() {
                    canvas.centred(rows + 1 + i, line, if i == 0 { 245 } else { 170 });
                }
                canvas.centred(canvas.rows - 1, "space again   q quit", 120);
            }
        }
    }

    /// The bottom line, only when paused or asked for.
    fn status(&self, canvas: &mut Canvas, f: f32, at: usize) {
        if !self.paused && self.note <= 0.0 {
            return;
        }
        let clock = |f: f32| {
            let s = (f / self.title.speed) as u32;
            format!("{}:{:02}", s / 60, s % 60)
        };
        let state = if self.paused { "paused" } else { "playing" };
        let left = format!(
            " {state}  {} / {}  drawing {} of {}  {} a second ",
            clock(f),
            clock(self.film.frames as f32),
            at + 1,
            self.film.drawings.len(),
            self.speed
        );
        let row = canvas.rows - 1;
        canvas.text(0, row, &" ".repeat(canvas.cols), 0);
        canvas.text(0, row, &left, 220);
        let space = canvas.cols.saturating_sub(left.chars().count() + 1);
        if let Some(keys) = [KEYS, KEYS_SHORT].into_iter().find(|k| k.chars().count() <= space) {
            canvas.text(canvas.cols - 1 - keys.chars().count(), row, keys, 130);
        }
    }

    /// Plays in the terminal until the end or `q`.
    pub fn run(&mut self, colours: Colours) -> io::Result<()> {
        let screen = Screen::enter()?;
        let mut painter = Painter::new(colours);
        let mut size = terminal::size()?;
        let mut canvas = Canvas::new(size.0.into(), size.1.into());
        let mut before = Instant::now();
        let (mut frames, mut bytes, mut told) = (0u64, 0usize, Instant::now());
        log::info!(
            "start {}x{} {colours:?}, {} drawings of {}x{}",
            size.0,
            size.1,
            self.film.drawings.len(),
            self.film.width,
            self.film.height
        );
        while !screen.stopped() {
            self.draw(&mut canvas);
            let out = painter.paint(&canvas);
            let mut stdout = io::stdout().lock();
            stdout.write_all(out.as_bytes())?;
            stdout.flush()?;
            drop(stdout);
            frames += 1;
            bytes += out.len();
            if told.elapsed() > Duration::from_secs(1) {
                let source = match self.scene {
                    Scene::Film(f) => self.film.drawings[self.film.at(f as u32)].source,
                    _ => 0,
                };
                log::debug!(
                    "{:?} scan frame {source} paused {} speed {} pictures {frames} bytes {bytes}",
                    self.scene,
                    self.paused,
                    self.speed
                );
                told = Instant::now();
            }
            // wait for the next drawing, a key or another size
            let due = Instant::now() + Duration::from_secs_f32(self.rest().max(0.002));
            let mut changed = false;
            while !changed && !screen.stopped() {
                // a signal is noticed within a tenth of a second
                let left = due.saturating_duration_since(Instant::now()).min(Duration::from_millis(100));
                if event::poll(left)? {
                    match event::read()? {
                        Event::Key(key) if key.kind != KeyEventKind::Release => {
                            log::debug!("key {:?} {:?}", key.code, key.modifiers);
                            let now = Instant::now();
                            if !self.go_on((now - before).as_secs_f32())
                                || !self.key(key.code, key.modifiers.contains(KeyModifiers::CONTROL))
                            {
                                return Ok(());
                            }
                            before = now;
                            changed = true;
                        }
                        Event::Resize(cols, rows) => {
                            size = (cols, rows);
                            log::debug!("size {cols}x{rows}");
                            canvas = Canvas::new(cols.into(), rows.into());
                            painter.renew();
                            changed = true;
                        }
                        _ => {}
                    }
                }
                if Instant::now() >= due {
                    changed = true;
                }
            }
            // some terminals are resized without telling
            let real = terminal::size()?;
            if real != size && real.0 > 0 && real.1 > 0 {
                size = real;
                canvas = Canvas::new(size.0.into(), size.1.into());
                painter.renew();
            }
            let now = Instant::now();
            // after a stopped process or a sleeping computer, go on where it was
            let passed =
                (now - before).as_secs_f32().min(if self.paused { f32::MAX } else { 0.5 + self.rest().min(10.0) });
            before = now;
            if !self.go_on(passed) {
                break;
            }
        }
        log::info!("end after {frames} pictures, {bytes} bytes");
        Ok(())
    }
}

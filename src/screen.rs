//! The terminal: what it can show, what is on it, and how it is left.

use std::fmt::Write as _;
use std::io::{self, Write};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use crossterm::{cursor, execute, terminal};

use crate::canvas::{Canvas, Cell, EMPTY};

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Colours {
    True,
    Palette,
    /// The terminal's own two colours, bold for bright.
    Plain,
}

impl Colours {
    pub fn named(name: &str) -> Option<Self> {
        match name {
            "true" => Some(Self::True),
            "256" => Some(Self::Palette),
            "none" => Some(Self::Plain),
            _ => None,
        }
    }

    /// Full colour when the terminal says so or is known to have it.
    pub fn found() -> Self {
        let read = |name| std::env::var(name).unwrap_or_default().to_lowercase();
        let (says, name) = (read("COLORTERM"), read("TERM"));
        let known = ["direct", "kitty", "ghostty", "alacritty", "foot", "wezterm", "contour"];
        if !read("NO_COLOR").is_empty() {
            Self::Plain
        } else if says.contains("truecolor")
            || says.contains("24bit")
            || known.iter().any(|word| name.contains(word))
            || std::env::var_os("WT_SESSION").is_some()
        {
            Self::True
        } else if name.contains("256") || cfg!(windows) {
            Self::Palette
        } else {
            Self::Plain
        }
    }

    fn ground(self) -> &'static str {
        match self {
            Self::True => "\x1b[0;48;2;10;10;11m",
            Self::Palette => "\x1b[0;48;5;232m",
            Self::Plain => "\x1b[0m",
        }
    }

    fn ink(self, light: u8, out: &mut String) {
        let share = |full: u32| 10 + (full - 10) * u32::from(light) / 255;
        let _ = match self {
            // the white of an old print, a little warm
            Self::True => write!(out, "\x1b[38;2;{};{};{}m", share(244), share(240), share(226)),
            Self::Palette => match light {
                250.. => write!(out, "\x1b[38;5;255m"),
                _ => write!(out, "\x1b[38;5;{}m", 234 + u32::from(light) * 21 / 255),
            },
            Self::Plain => write!(out, "\x1b[{}m", if light > 220 { 1 } else { 22 }),
        };
    }
}

/// Turns canvases into terminal output, sending only what changed.
pub struct Painter {
    colours: Colours,
    size: (usize, usize),
    shown: Vec<Cell>,
}

impl Painter {
    pub fn new(colours: Colours) -> Self {
        Self { colours, size: (0, 0), shown: Vec::new() }
    }

    /// Forget what is on screen; the next picture is sent whole.
    pub fn renew(&mut self) {
        self.size = (0, 0);
    }

    pub fn paint(&mut self, canvas: &Canvas) -> String {
        let mut out = String::from("\x1b[?2026h");
        let size = (canvas.cols, canvas.rows);
        if self.size != size {
            self.size = size;
            self.shown = vec![EMPTY; size.0 * size.1];
            let _ = write!(out, "{}\x1b[2J", self.colours.ground());
        }
        let mut light = None;
        for row in 0..canvas.rows {
            // where the cursor stands in this row, if it does
            let mut at = None;
            for col in 0..canvas.cols {
                let cell = canvas.cell(col, row);
                let old = &mut self.shown[row * canvas.cols + col];
                if *old == cell {
                    continue;
                }
                match at {
                    Some(x) if x == col => {}
                    // a short gap is cheaper written again than jumped over
                    _ => {
                        let _ = write!(out, "\x1b[{};{}H", row + 1, col + 1);
                    }
                }
                if cell.glyph != ' ' && light != Some(cell.light) {
                    self.colours.ink(cell.light, &mut out);
                    light = Some(cell.light);
                }
                out.push(cell.glyph);
                *old = cell;
                at = Some(col + 1);
            }
        }
        out.push_str("\x1b[?2026l");
        out
    }
}

/// The full screen without a cursor; dropping it brings the shell's screen
/// back, also after a panic or a signal.
pub struct Screen {
    stop: Arc<AtomicBool>,
}

impl Screen {
    pub fn enter() -> io::Result<Self> {
        let stop = Arc::new(AtomicBool::new(false));
        #[cfg(unix)]
        {
            use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM};
            for signal in [SIGHUP, SIGINT, SIGTERM] {
                signal_hook::flag::register(signal, Arc::clone(&stop))?;
            }
            let stop = Arc::clone(&stop);
            std::thread::spawn(move || watch(&stop));
        }
        let screen = Self { stop };
        let before = std::panic::take_hook();
        std::panic::set_hook(Box::new(move |panic| {
            leave();
            before(panic);
        }));
        terminal::enable_raw_mode()?;
        execute!(io::stdout(), terminal::EnterAlternateScreen, cursor::Hide, terminal::DisableLineWrap)?;
        Ok(screen)
    }

    pub fn stopped(&self) -> bool {
        self.stop.load(Ordering::Relaxed)
    }
}

impl Drop for Screen {
    fn drop(&mut self) {
        leave();
    }
}

/// Ends the program when its terminal is gone, or when a signal came and the
/// player does not get round to it: crossterm reads a closed terminal for
/// ever, at full speed, and nobody would see it.
#[cfg(unix)]
fn watch(stop: &AtomicBool) {
    use std::time::Duration;
    let mut nothing = 0;
    loop {
        let mut input = libc::pollfd { fd: 0, events: libc::POLLIN, revents: 0 };
        let mut waiting: libc::c_int = 0;
        // SAFETY: one valid entry, and the count says one; FIONREAD fills an int
        let (some, asked) = unsafe { (libc::poll(&mut input, 1, 250), libc::ioctl(0, libc::FIONREAD, &mut waiting)) };
        // macOS only says that there is something to read, and then there is
        // nothing; once may be a key the player was quicker to read
        let empty = some > 0 && input.revents & libc::POLLIN != 0 && (asked != 0 || waiting == 0);
        nothing = if empty { nothing + 1 } else { 0 };
        if some > 0 && input.revents & (libc::POLLHUP | libc::POLLERR) != 0 || nothing > 3 {
            log::info!("the terminal is gone");
            std::process::exit(0);
        }
        if stop.load(Ordering::Relaxed) {
            std::thread::sleep(Duration::from_secs(1));
            log::info!("ended by a signal while the player was stuck");
            // beside this thread, for a terminal nobody reads blocks it too
            std::thread::spawn(leave);
            std::thread::sleep(Duration::from_millis(300));
            std::process::exit(0);
        }
        if some != 0 {
            // a key, which is the player's to read
            std::thread::sleep(Duration::from_millis(250));
        }
    }
}

fn leave() {
    let mut out = io::stdout();
    let _ = out.write_all(b"\x1b[?2026l\x1b[0m");
    let _ = execute!(out, terminal::EnableLineWrap, cursor::Show, terminal::LeaveAlternateScreen);
    let _ = terminal::disable_raw_mode();
}

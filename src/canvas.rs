//! Lines and shapes on a grid of Braille dots, two by four to a character.

use crate::film::{Drawing, Point, Shape};

/// How a cell looks: its character and how bright it is (0 to 255).
#[derive(Clone, Copy, PartialEq)]
pub struct Cell {
    pub glyph: char,
    pub light: u8,
}

pub const EMPTY: Cell = Cell { glyph: ' ', light: 0 };

pub struct Canvas {
    pub cols: usize,
    pub rows: usize,
    /// Brightness of every dot, 0 is off.
    dots: Vec<u8>,
    text: Vec<Option<Cell>>,
}

/// Where a picture goes on the canvas: dots per unit and the top left corner.
#[derive(Clone, Copy)]
pub struct Place {
    pub scale: f32,
    pub x: f32,
    pub y: f32,
}

impl Place {
    /// The part (left, top, right, bottom) of a picture as large as it fits.
    pub fn fit(canvas: &Canvas, (left, top, right, bottom): (f32, f32, f32, f32)) -> Self {
        let (w, h) = ((canvas.cols * 2) as f32, (canvas.rows * 4) as f32);
        let scale = (w / (right - left)).min(h / (bottom - top));
        Self {
            scale,
            x: (w - (right - left) * scale) / 2.0 - left * scale,
            y: (h - (bottom - top) * scale) / 2.0 - top * scale,
        }
    }

    fn put(&self, (x, y): Point) -> Point {
        (x * self.scale + self.x, y * self.scale + self.y)
    }
}

/// Order in which the dots of a 4x4 square light up as a tone gets brighter.
const SCREEN: [[u8; 4]; 4] = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]];

impl Canvas {
    pub fn new(cols: usize, rows: usize) -> Self {
        Self { cols, rows, dots: vec![0; cols * rows * 8], text: vec![None; cols * rows] }
    }

    pub fn clear(&mut self) {
        self.dots.fill(0);
        self.text.fill(None);
    }

    fn dot(&mut self, x: i32, y: i32, light: u8) {
        if x >= 0 && y >= 0 && (x as usize) < self.cols * 2 && (y as usize) < self.rows * 4 {
            let dot = &mut self.dots[y as usize * self.cols * 2 + x as usize];
            *dot = (*dot).max(light);
        }
    }

    pub fn drawing(&mut self, drawing: &Drawing, place: Place) {
        for group in drawing.shapes.chunk_by(|a, b| a.tone == b.tone) {
            self.shapes(group, place);
        }
        for stroke in &drawing.strokes {
            self.stroke(&stroke.points, stroke.width, 255, place);
        }
    }

    pub fn stroke(&mut self, points: &[Point], width: f32, light: u8, place: Place) {
        // thin lines read best at exactly one dot
        let radius = width * place.scale * 0.5 * 0.85;
        let mut points = points.iter().map(|p| place.put(*p));
        let Some(mut from) = points.next() else { return };
        let mut any = false;
        for to in points {
            any = true;
            if radius < 0.85 {
                self.thin(from, to, light)
            } else {
                self.thick(from, to, radius, light)
            }
            from = to;
        }
        if !any {
            self.thin(from, from, light);
        }
    }

    /// One dot wide, without corners doubled.
    fn thin(&mut self, from: Point, to: Point, light: u8) {
        let (mut x, mut y) = (from.0.floor() as i32, from.1.floor() as i32);
        let (x1, y1) = (to.0.floor() as i32, to.1.floor() as i32);
        // far outside the canvas nothing shows and the walk could be endless
        if [x, y, x1, y1].iter().any(|v| v.abs() > 20_000) {
            return;
        }
        let (dx, dy) = ((x1 - x).abs(), -(y1 - y).abs());
        let (sx, sy) = ((x1 - x).signum(), (y1 - y).signum());
        let mut error = dx + dy;
        loop {
            self.dot(x, y, light);
            if (x, y) == (x1, y1) {
                return;
            }
            let twice = 2 * error;
            if twice >= dy {
                error += dy;
                x += sx;
            }
            if twice <= dx {
                error += dx;
                y += sy;
            }
        }
    }

    /// Every dot whose middle is within the radius of the line.
    fn thick(&mut self, a: Point, b: Point, radius: f32, light: u8) {
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let length = (dx * dx + dy * dy).max(1e-6);
        let limit = |v: f32, max: usize| v.clamp(-1.0, max as f32 + 1.0) as i32;
        let (left, right) = (limit(a.0.min(b.0) - radius, self.cols * 2), limit(a.0.max(b.0) + radius, self.cols * 2));
        let (top, bottom) = (limit(a.1.min(b.1) - radius, self.rows * 4), limit(a.1.max(b.1) + radius, self.rows * 4));
        for y in top..=bottom {
            for x in left..=right {
                let (px, py) = (x as f32 + 0.5 - a.0, y as f32 + 0.5 - a.1);
                let t = ((px * dx + py * dy) / length).clamp(0.0, 1.0);
                let (ex, ey) = (px - t * dx, py - t * dy);
                if ex * ex + ey * ey <= radius * radius {
                    self.dot(x, y, light);
                }
            }
        }
    }

    /// Filled outlines of one tone: solid white, or a pattern of dots. An
    /// outline inside another is a hole. Tones are stacked, the brighter ones
    /// lie inside the darker.
    fn shapes(&mut self, shapes: &[Shape], place: Place) {
        let outlines: Vec<Vec<Point>> =
            shapes.iter().map(|s| s.outline.iter().map(|p| place.put(*p)).collect()).collect();
        let (share, light) = match shapes[0].tone {
            1 => (3, 110),
            2 => (5, 135),
            3 => (8, 165),
            4 => (11, 200),
            5 => (14, 235),
            _ => (16, 255),
        };
        let top = outlines.iter().flatten().map(|p| p.1).fold(f32::MAX, f32::min).max(0.0) as i32;
        let bottom = outlines.iter().flatten().map(|p| p.1).fold(0.0, f32::max).min((self.rows * 4) as f32) as i32;
        let mut hits: Vec<f32> = Vec::new();
        for y in top..=bottom {
            let middle = y as f32 + 0.5;
            hits.clear();
            for points in &outlines {
                for (a, b) in points.iter().zip(points.iter().cycle().skip(1)) {
                    if (a.1 <= middle) != (b.1 <= middle) {
                        hits.push(a.0 + (middle - a.1) / (b.1 - a.1) * (b.0 - a.0));
                    }
                }
            }
            hits.sort_by(f32::total_cmp);
            for pair in hits.chunks_exact(2) {
                let from = (pair[0] - 0.5).ceil().max(0.0) as i32;
                let to = (pair[1] - 0.5).floor().min((self.cols * 2) as f32) as i32;
                for x in from..=to {
                    if SCREEN[(y & 3) as usize][(x & 3) as usize] < share {
                        self.dot(x, y, light);
                    }
                }
            }
        }
    }

    /// Plain characters on top of the picture.
    pub fn text(&mut self, col: usize, row: usize, text: &str, light: u8) {
        for (i, glyph) in text.chars().enumerate() {
            if row < self.rows && col + i < self.cols {
                self.text[row * self.cols + col + i] = Some(Cell { glyph, light });
            }
        }
    }

    pub fn centred(&mut self, row: usize, text: &str, light: u8) {
        self.text(self.cols.saturating_sub(text.chars().count()) / 2, row, text, light);
    }

    pub fn cell(&self, col: usize, row: usize) -> Cell {
        if let Some(cell) = self.text[row * self.cols + col] {
            return cell;
        }
        const BITS: [[u8; 2]; 4] = [[0x01, 0x08], [0x02, 0x10], [0x04, 0x20], [0x40, 0x80]];
        let (mut bits, mut light) = (0, 0);
        for (dy, pair) in BITS.iter().enumerate() {
            for (dx, bit) in pair.iter().enumerate() {
                let dot = self.dots[(row * 4 + dy) * self.cols * 2 + col * 2 + dx];
                if dot > 0 {
                    bits |= bit;
                    light = light.max(dot);
                }
            }
        }
        if bits == 0 { EMPTY } else { Cell { glyph: char::from_u32(0x2800 + u32::from(bits)).unwrap_or(' '), light } }
    }
}

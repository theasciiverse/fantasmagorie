//! A film of lines: the file `tools/trace.py` writes, and its drawings.
//!
//! `LINES1`, then little endian: width, height (u16, in units of a quarter
//! pixel of the scan), number of drawings (u16), length of the rest unpacked
//! (u32), then the rest, zlib packed. Per drawing: how many film frames it is
//! held, its frame number in the scan, the number of shapes and of strokes; a
//! shape is a tone byte and its outline, a stroke a width byte (sixteenths of
//! a scan pixel) and its points. Numbers are zigzag varints, points are steps
//! from the point before.

pub type Point = (f32, f32);

pub struct Shape {
    /// 1 (darkest) to 5 (brightest) for photographed parts, 9 for solid white.
    pub tone: u8,
    pub outline: Vec<Point>,
}

pub struct Stroke {
    pub width: f32,
    pub points: Vec<Point>,
}

pub struct Drawing {
    pub hold: u32,
    pub source: u32,
    pub shapes: Vec<Shape>,
    pub strokes: Vec<Stroke>,
}

pub struct Film {
    pub width: f32,
    pub height: f32,
    pub drawings: Vec<Drawing>,
    /// First film frame of every drawing.
    pub starts: Vec<u32>,
    pub frames: u32,
}

struct Reader<'a>(&'a [u8]);

impl Reader<'_> {
    fn byte(&mut self) -> Option<u8> {
        let (first, rest) = self.0.split_first()?;
        self.0 = rest;
        Some(*first)
    }

    fn number(&mut self) -> Option<i32> {
        let (mut value, mut shift) = (0u32, 0);
        loop {
            let byte = self.byte()?;
            value |= u32::from(byte & 127).checked_shl(shift)?;
            shift += 7;
            if byte < 128 {
                return Some((value >> 1) as i32 ^ -((value & 1) as i32));
            }
        }
    }

    fn count(&mut self) -> Option<usize> {
        // nothing takes less than a byte, so a larger count is a broken file
        usize::try_from(self.number()?).ok().filter(|n| *n <= self.0.len())
    }

    /// Points come in quarter pixels of the scan and are kept in scan pixels.
    fn points(&mut self) -> Option<Vec<Point>> {
        let (mut x, mut y) = (0, 0);
        (0..self.count()?)
            .map(|_| {
                x += self.number()?;
                y += self.number()?;
                Some((x as f32 / 4.0, y as f32 / 4.0))
            })
            .collect()
    }
}

impl Film {
    pub fn read(data: &[u8]) -> Option<Self> {
        let body = data.strip_prefix(b"LINES1")?;
        let short = |at: usize| Some(u16::from_le_bytes([*body.get(at)?, *body.get(at + 1)?]));
        let (width, height, count) = (short(0)?, short(2)?, short(4)?);
        let body = miniz_oxide::inflate::decompress_to_vec_zlib(body.get(10..)?).ok()?;
        let mut from = Reader(&body);
        let (mut drawings, mut starts, mut frames) = (Vec::new(), Vec::new(), 0);
        for _ in 0..count {
            let hold = u32::try_from(from.number()?).ok()?.max(1);
            let source = u32::try_from(from.number()?).ok()?;
            let (shapes, strokes) = (from.count()?, from.count()?);
            drawings.push(Drawing {
                hold,
                source,
                shapes: (0..shapes)
                    .map(|_| Some(Shape { tone: from.byte()?, outline: from.points()? }))
                    .collect::<Option<_>>()?,
                strokes: (0..strokes)
                    .map(|_| Some(Stroke { width: f32::from(from.byte()?) / 16.0, points: from.points()? }))
                    .collect::<Option<_>>()?,
            });
            starts.push(frames);
            frames += hold;
        }
        let (width, height) = (f32::from(width) / 4.0, f32::from(height) / 4.0);
        Some(Self { width, height, drawings, starts, frames })
    }

    /// The drawing on screen at a film frame.
    pub fn at(&self, frame: u32) -> usize {
        self.starts.partition_point(|start| *start <= frame).saturating_sub(1)
    }
}

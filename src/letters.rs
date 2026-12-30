//! Hand-lettered capitals made of strokes, for title cards. They are drawn
//! anew several times a second with a small wobble, as a cartoon of 1908 is.

use crate::canvas::{Canvas, Place};
use crate::film::Point;

/// Strokes of a letter, six units high from the top: `~` marks a curve
/// through its points, everything else goes straight.
fn strokes(letter: char) -> (&'static str, f32) {
    match letter {
        'A' => ("0,6 2,0 4,6|.8,3.8 3.3,3.8", 4.0),
        'B' => ("0,0 0,6|~0,0 2.2,.2 2.6,1.4 1.9,2.6 0,2.8|~0,2.8 2.7,3.1 3.2,4.4 2.4,5.8 0,6", 3.2),
        'C' => ("~3.7,1 2.4,0 .8,.7 0,3 .8,5.3 2.4,6 3.8,5", 3.8),
        'D' => ("0,0 0,6|~0,0 2.6,.4 3.8,3 2.6,5.6 0,6", 3.8),
        'E' => ("3,0 0,0 0,6 3.1,6|0,2.9 2.4,2.8", 3.1),
        'É' => ("3,0 0,0 0,6 3.1,6|0,2.9 2.4,2.8|1,-.8 2.2,-1.8", 3.1),
        'F' => ("3.1,0 0,0 0,6|0,2.9 2.3,2.8", 3.0),
        'G' => ("~3.7,1 2.4,0 .8,.7 0,3 .8,5.3 2.4,6 3.8,5 3.8,3.4|3.9,3.4 2.3,3.4", 4.0),
        'H' => ("0,0 0,6|3.6,0 3.6,6|0,3 3.6,2.9", 3.6),
        'I' => ("0,0 0,6", 0.2),
        'J' => ("~2.4,0 2.4,4.4 1.5,6 0,5.1", 2.4),
        'K' => ("0,0 0,6|3.3,0 0,3.4|1.1,2.4 3.5,6", 3.5),
        'L' => ("0,0 0,6 3,6", 3.0),
        'M' => ("0,6 .5,0 2.4,4 4.3,0 4.8,6", 4.8),
        'N' => ("0,6 0,0 3.7,6 3.7,0", 3.7),
        'O' => ("~2.1,0 .5,.9 0,3 .6,5.2 2.1,6 3.7,5.1 4.2,3 3.6,.8 2.1,0", 4.2),
        'P' => ("0,0 0,6|~0,0 2.4,.2 3.1,1.6 2.3,3.1 0,3.3", 3.1),
        'Q' => ("~2.1,0 .5,.9 0,3 .6,5.2 2.1,6 3.7,5.1 4.2,3 3.6,.8 2.1,0|2.6,4.5 4.3,6.4", 4.3),
        'R' => ("0,0 0,6|~0,0 2.4,.2 3,1.5 2.2,2.9 0,3.1|1.4,3.1 3.4,6", 3.4),
        'S' => ("~3.1,.9 1.7,0 .3,.9 .6,2.3 2.6,3.4 3.2,4.8 1.7,6 0,5", 3.2),
        'T' => ("0,0 3.9,0|1.9,0 1.9,6", 3.9),
        'U' => ("~0,0 0,4 .8,5.7 1.9,6 3,5.6 3.7,4 3.7,0", 3.7),
        'V' => ("0,0 2,6 4,0", 4.0),
        'W' => ("0,0 1.3,6 2.7,1.4 4.1,6 5.4,0", 5.4),
        'X' => ("0,0 3.7,6|3.6,0 0,6", 3.7),
        'Y' => ("0,0 1.9,3 3.8,0|1.9,3 1.9,6", 3.8),
        'Z' => ("0,0 3.6,0 0,6 3.7,6", 3.7),
        '-' => ("0,3 1.8,3", 1.8),
        _ => ("", 1.6),
    }
}

/// A smooth curve through the points.
fn curve(points: &[Point]) -> Vec<Point> {
    let mut out = Vec::new();
    for i in 0..points.len().saturating_sub(1) {
        let at = |j: isize| points[(i as isize + j).clamp(0, points.len() as isize - 1) as usize];
        let (a, b, c, d) = (at(-1), at(0), at(1), at(2));
        for step in 0..8 {
            let t = step as f32 / 8.0;
            let mix = |a: f32, b: f32, c: f32, d: f32| {
                b + 0.5 * t * (c - a + t * (2.0 * a - 5.0 * b + 4.0 * c - d + t * (3.0 * (b - c) + d - a)))
            };
            out.push((mix(a.0, b.0, c.0, d.0), mix(a.1, b.1, c.1, d.1)));
        }
    }
    out.extend(points.last());
    out
}

fn length(points: &[Point]) -> f32 {
    points.windows(2).map(|p| (p[1].0 - p[0].0).hypot(p[1].1 - p[0].1)).sum()
}

/// The beginning of a line, as far as the pen has come.
fn begun(points: &[Point], mut left: f32) -> Vec<Point> {
    let mut out: Vec<Point> = points.first().copied().into_iter().collect();
    for pair in points.windows(2) {
        let step = length(pair);
        if step >= left {
            let t = left / step.max(1e-6);
            out.push((pair[0].0 + (pair[1].0 - pair[0].0) * t, pair[0].1 + (pair[1].1 - pair[0].1) * t));
            break;
        }
        left -= step;
        out.push(pair[1]);
    }
    out
}

/// A word in the middle of a box of dots (left, top, right, bottom), written
/// as far as `share` (0 to 1). `beat` picks the wobble.
pub fn word(canvas: &mut Canvas, text: &str, area: (f32, f32, f32, f32), share: f32, beat: u32) {
    const GAP: f32 = 1.3;
    let width: f32 = text.chars().map(|c| strokes(c).1 + GAP).sum::<f32>() - GAP;
    let scale = ((area.2 - area.0) / width).min((area.3 - area.1) / 6.0);
    let place = Place {
        scale,
        x: (area.0 + area.2 - width * scale) / 2.0,
        y: (area.1 + area.3 - 6.0 * scale) / 2.0,
    };
    let mut lines = Vec::new();
    let mut left = 0.0;
    for letter in text.chars() {
        let (shape, wide) = strokes(letter);
        for stroke in shape.split('|').filter(|s| !s.is_empty()) {
            let points: Vec<Point> = stroke
                .trim_start_matches('~')
                .split(' ')
                .filter_map(|p| p.split_once(','))
                .enumerate()
                .map(|(i, (x, y))| {
                    let seed = beat.wrapping_mul(7919) ^ (lines.len() as u32).wrapping_mul(104_729) ^ i as u32;
                    let (dx, dy) = (noise(seed), noise(seed ^ 0x5bd1));
                    (left + x.parse().unwrap_or(0.0) + dx * 0.13, y.parse::<f32>().unwrap_or(0.0) + dy * 0.13)
                })
                .collect();
            lines.push(if stroke.starts_with('~') { curve(&points) } else { points });
        }
        left += wide + GAP;
    }
    let mut ink = lines.iter().map(|l| length(l)).sum::<f32>() * share;
    for line in &lines {
        if ink <= 0.0 {
            break;
        }
        canvas.stroke(&begun(line, ink), 0.62, 255, place);
        ink -= length(line);
    }
}

/// -1 to 1, the same for the same seed.
fn noise(seed: u32) -> f32 {
    let mut v = seed.wrapping_mul(0x9E37_79B9);
    v ^= v >> 15;
    v = v.wrapping_mul(0x85EB_CA6B);
    v ^= v >> 13;
    (v & 0xffff) as f32 / 32767.5 - 1.0
}

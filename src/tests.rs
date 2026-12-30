use crate::canvas::{Canvas, Place};
use crate::film::Film;
use crate::player::{Player, Scene};
use crate::screen::{Colours, Painter};
use crate::{FILM, TITLE};

fn film() -> Film {
    Film::read(FILM).expect("the film reads")
}

#[test]
fn every_drawing_has_lines_inside_the_picture() {
    let film = film();
    assert!(film.drawings.len() > 700);
    for drawing in &film.drawings {
        for (x, y) in drawing.strokes.iter().flat_map(|s| &s.points) {
            assert!(*x >= -2.0 && *x <= film.width + 2.0 && *y >= -2.0 && *y <= film.height + 2.0);
        }
    }
    let empty = film.drawings.iter().filter(|d| d.strokes.is_empty() && d.shapes.is_empty()).count();
    assert!(empty < 5, "{empty} empty drawings");
}

#[test]
fn frames_find_their_drawing() {
    let film = film();
    for (i, start) in film.starts.iter().enumerate() {
        assert_eq!(film.at(*start), i);
        assert_eq!(film.at(*start + film.drawings[i].hold - 1), i);
    }
}

#[test]
fn a_damaged_film_is_refused() {
    assert!(Film::read(b"").is_none());
    assert!(Film::read(b"LINES1").is_none());
    assert!(Film::read(&FILM[..FILM.len() / 2]).is_none());
}

#[test]
fn draws_at_every_size() {
    let film = film();
    let mut player = Player::new(&TITLE, &film);
    for (cols, rows) in [(1, 1), (3, 40), (19, 7), (20, 8), (80, 24), (100, 30), (200, 60), (400, 20), (30, 200)] {
        let mut canvas = Canvas::new(cols, rows);
        for scene in [Scene::Card(0.4), Scene::Card(4.0), Scene::Film(300.0), Scene::Film(1450.0), Scene::End(2.0)] {
            player.scene = scene;
            player.draw(&mut canvas);
            for colours in [Colours::True, Colours::Palette, Colours::Plain] {
                assert!(!Painter::new(colours).paint(&canvas).is_empty());
            }
        }
    }
}

#[test]
fn the_painter_sends_only_changes() {
    let film = film();
    let mut canvas = Canvas::new(80, 24);
    canvas.drawing(&film.drawings[400], Place::fit(&canvas, TITLE.view));
    let mut painter = Painter::new(Colours::True);
    let first = painter.paint(&canvas).len();
    let second = painter.paint(&canvas).len();
    assert!(first > 1000 && second < 30, "{first} then {second}");
}

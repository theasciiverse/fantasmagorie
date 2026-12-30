#!/usr/bin/env python3
"""Runs the program in a pseudo terminal: keys, resizing, signals, the state
it leaves the terminal in, and what it costs. The film has no sound.

try.py check PROGRAM
try.py measure PROGRAM COLSxROWS [SECONDS]
"""
import fcntl, os, pty, re, select, signal, struct, subprocess, sys, termios, time


class Run:
    def __init__(self, program, args=(), cols=80, rows=24, env=None):
        self.err = open(os.devnull, "wb")
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            os.dup2(self.err.fileno(), 2)
            os.environ.update({"TERM": "xterm-256color", "COLORTERM": "truecolor"} | (env or {}))
            os.execv(program, [program, *args])
        self.before = termios.tcgetattr(self.fd)
        self.out, self.code, self.total = bytearray(), None, 0

    def read(self, seconds):
        end, got = time.time() + seconds, 0
        while (left := end - time.time()) > 0:
            if select.select([self.fd], [], [], left)[0]:
                try:
                    data = os.read(self.fd, 1 << 20)
                except OSError:
                    break
                if not data:
                    break
                got += len(data); self.out += data
        self.total += got
        return got

    def key(self, text, wait=0.4):
        self.out.clear(); os.write(self.fd, text.encode()); return self.read(wait)

    def says(self):
        return re.sub(r"\x1b\[[?0-9;]*[a-zA-Z]", "", self.out.decode(errors="replace"))

    def size(self, cols, rows, wait=0.5):
        self.out.clear()
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        return self.read(wait)

    def cpu(self):
        f = open(f"/proc/{self.pid}/stat").read().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")

    def ended(self, seconds=3):
        stop = time.time() + seconds
        while time.time() < stop:
            self.read(0.05)
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.code = os.waitstatus_to_exitcode(status)
                return True
        os.kill(self.pid, signal.SIGKILL); os.waitpid(self.pid, 0)
        return False

    def restored(self):
        tail = bytes(self.out[-400:])
        return b"\x1b[?1049l" in tail and b"\x1b[?25h" in tail and termios.tcgetattr(self.fd)[3] == self.before[3]


def number(run):
    m = re.findall(r"drawing (\d+)", run.says())
    return int(m[-1]) if m else None


def check(program):
    bad = 0

    def that(what, ok):
        nonlocal bad
        bad += not ok
        print("ok  " if ok else "BAD ", what)

    r = Run(program); r.read(1.0)
    that("opening card", "Émile Cohl" in r.says() and "space pause" in r.says())
    r.key(" ", 1.0); r.key(" ")
    that("space starts, then pauses", "paused" in r.says())
    that("a paused film sends nothing", r.key("", .6) == 0)
    r.key("?"); a = number(r) or 0
    r.size(100, 30); a = number(r); r.key("."); r.size(101, 30); b = number(r)
    r.key(","); r.key(","); r.size(100, 30); c = number(r)
    that(f"one drawing on and back ({a}, {b}, {c})", b == a + 1 and c == a - 1)
    r.key("\x1b[C"); r.size(99, 30); d = number(r); r.key("\x1b[D"); r.size(100, 30)
    that(f"five seconds on and back ({d}, {number(r)})", d > c + 20 and abs(number(r) - c) <= 1)
    for size in [(80, 24), (200, 60), (20, 8), (10, 3), (1, 1), (300, 90), (500, 140), (80, 24)]:
        r.size(*size, .25)
    that("sizes from 1x1 to 500x140", r.key(" ", .8) > 0)
    r.key("r", .5)
    that("restart", "1908" in r.says())
    r.key("q")
    that("q quits and leaves the terminal as it was", r.ended() and r.code == 0 and r.restored())
    for name, keys in (("Esc", "\x1b"), ("Ctrl-C", "\x03")):
        r = Run(program, ["--from", "10"]); r.read(.5); r.key(keys)
        that(f"{name} quits", r.ended() and r.code == 0 and r.restored())
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        r = Run(program, ["--from", "10"]); r.read(.5); os.kill(r.pid, sig)
        that(f"{sig.name} ends it cleanly", r.ended() and r.code == 0 and r.restored())
    r = Run(program, ["--from", "104"]); r.read(3.0)
    that("film end leads to the end card", "drawn and filmed by" in r.says()); r.key("q"); r.ended()
    r = Run(program, ["--from", "20"], env={"NO_COLOR": "1"}); r.read(.8)
    that("no colours with NO_COLOR", b"38;" not in r.out and b"48;" not in r.out); r.key("q"); r.ended()
    r = Run(program, ["--from", "20"], env={"COLORTERM": ""}); r.read(.8)
    that("256 colours without COLORTERM", b"38;5;" in r.out and b";2;" not in r.out); r.key("q"); r.ended()
    p = subprocess.run([program], capture_output=True, stdin=subprocess.DEVNULL)
    that("no terminal: one plain line", p.returncode == 1 and p.stderr.count(b"\n") == 1)
    return bad


def measure(program, size, seconds):
    cols, rows = map(int, size.split("x"))
    r = Run(program, ["--from", "0"], cols, rows); r.read(.3)
    c, t, b = r.cpu(), time.time(), r.total
    r.read(seconds); r.out.clear()
    e = time.time() - t
    print(f"{size}: {100 * (r.cpu() - c) / e:.1f} % of one core, {(r.total - b) / e / 1000:.0f} kB a second")
    r.key("q"); r.ended()


if sys.argv[1] == "check":
    sys.exit(bool(check(sys.argv[2])))
measure(sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 100)

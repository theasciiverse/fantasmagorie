"""Checks Fantasmagorie on any system, for the workflows: the opening card, the
keys, other window sizes, 24-bit and 256 colors and none, the end of the film,
the ways to leave, and closing the terminal while it plays, after which nothing
may stay behind. Fails when something is not what it should be. The program
writes no files and makes no sound.

    python play-check.py PATH/TO/fantasmagorie
    (pip install pyte ptyprocess; on Windows pyte pywinpty)
"""
import gc
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

import pyte

WINDOWS = sys.platform == "win32"
sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
program = os.path.abspath(sys.argv[1])
home = tempfile.mkdtemp()
base = {k: v for k, v in os.environ.items()
        if not k.startswith(("VTE_", "TERM_PROGRAM", "KITTY_", "GHOSTTY_", "WT_", "TMUX", "NO_COLOR"))}
base.update(HOME=home, TERM="xterm-256color", COLORTERM="truecolor", LANG="C.UTF-8", RUST_LOG="debug")


class Show:
    count = 0

    def __init__(self, *args, cols=100, rows=30, **settings):
        Show.count += 1
        self.log = os.path.join(home, f"{Show.count}.log")
        self.screen = pyte.Screen(cols, rows)
        self.stream = pyte.Stream(self.screen)
        self.rest, self.raw = "", ""
        self.lock = threading.Lock()
        run = {k: v for k, v in dict(base, **settings).items() if v is not None}
        if WINDOWS:
            from winpty import PtyProcess
            script = os.path.join(home, f"{Show.count}.cmd")
            with open(script, "w") as file:
                file.write(f"@{subprocess.list2cmdline([program, *args])} 2>\"{self.log}\"\n@exit %errorlevel%\n")
            self.pty = PtyProcess.spawn(["cmd.exe", "/c", script], dimensions=(rows, cols), env=run)
        else:
            from ptyprocess import PtyProcessUnicode
            self.pty = PtyProcessUnicode.spawn(
                ["/bin/sh", "-c", 'log=$1; shift; exec "$@" 2>"$log"', "sh", self.log, program, *args],
                dimensions=(rows, cols), env=run)
        threading.Thread(target=self.read, args=(self.pty,), daemon=True).start()

    def read(self, pty):
        while True:
            try:
                text = pty.read(65536)
            except Exception:
                return
            for query, answer in (("\x1b[6n", "\x1b[1;1R"), ("\x1b[c", "\x1b[?62;22c")):
                if query in text:
                    pty.write(answer)
            self.raw = (self.raw + text)[-400000:]
            text = self.rest + text
            cut = text.rfind("\x1b")
            self.rest = ""
            if cut >= 0 and not re.match(r"\x1b(\[[0-9;:<>?=$ ]*[a-zA-Z~]|[^\[_\]P])", text[cut:]):
                text, self.rest = text[:cut], text[cut:]
            with self.lock:
                self.stream.feed(re.sub(r"\x1b\[([<>?=][0-9;]*u|\?[0-9;]*\$p|>[0-9;]*q)", "", text))

    def text(self):
        with self.lock:
            return "\n".join(self.screen.display)

    def dots(self):
        return sum("\u2801" <= c <= "\u28ff" for c in self.text())

    def logged(self):
        with open(self.log, encoding="utf-8", errors="replace") as file:
            return file.read()

    def fail(self, what):
        print(self.text())
        print("".join(self.logged().splitlines(True)[-25:]))
        sys.exit(f"FAILED   {what}")

    def wait(self, what, seen, seconds=20):
        end = time.time() + seconds
        while time.time() < end:
            if seen():
                print(f"ok       {what}")
                return
            time.sleep(0.05)
        self.fail(what)

    def key(self, text):
        self.pty.write(text)

    def drawing(self):
        """The number of the drawing in the bottom line, 0 without one."""
        found = re.search(r"drawing (\d+) of", self.text())
        return int(found[1]) if found else 0

    def size(self, cols, rows):
        with self.lock:
            self.screen.resize(rows, cols)
            self.screen.reset()
        self.pty.setwinsize(rows, cols)
        self.wait(f"it hears of {cols}x{rows}", lambda: f"size {cols}x{rows}" in self.logged())

    def leaves(self, how):
        end = time.time() + 20
        while self.pty.isalive():
            if time.time() > end:
                self.fail(f"it does not leave: {how}")
            time.sleep(0.05)
        if self.pty.exitstatus != 0:
            self.fail(f"{how}: exit status {self.pty.exitstatus}")
        time.sleep(0.3)
        if not WINDOWS and not ("\x1b[?1049l" in self.raw and "\x1b[?25h" in self.raw):
            self.fail(f"{how}: the terminal is not given back")
        print(f"ok       {how}")


print("--- without a terminal")
out = subprocess.run([program], stdin=subprocess.DEVNULL, capture_output=True, text=True)
assert out.returncode == 1 and len(out.stderr.splitlines()) == 1 and "terminal" in out.stderr, out
print("ok       one line:", out.stderr.strip())
print("        ", subprocess.run([program, "--version"], capture_output=True, text=True, check=True).stdout.strip())

print("--- the film, 100x30")
show = Show()
show.wait("the opening card", lambda: "Émile Cohl   1908" in show.text() and "space pause" in show.text())
show.wait("its letters, in Braille", lambda: show.dots() > 100)
show.key(" ")
show.wait("space starts the film", lambda: "1908" not in show.text() and "Film(" in show.logged())
show.key("\x1b[C" * 15)  # the elephant
show.wait("right goes on, and the elephant is there", lambda: show.dots() > 150)
show.key(" ")
show.wait("space pauses", lambda: "paused" in show.text() and show.drawing())
at = show.drawing()
show.key(".")
show.wait("full stop: one drawing on", lambda: show.drawing() == at + 1)
show.key(",,")
show.wait("comma: back", lambda: show.drawing() == at - 1)
print(show.text())
show.key("\x1b[D")
show.wait("left: five seconds back", lambda: 0 < show.drawing() < at - 20)
show.key("\x1b[C")
show.wait("right: five seconds on", lambda: abs(show.drawing() - at) <= 2)
for cols, rows in ((80, 24), (140, 45), (30, 40)):
    show.size(cols, rows)
    show.wait("the picture fits it", lambda: show.dots() > cols and "paused" in show.text())
show.size(15, 6)
show.size(100, 30)
show.wait("and back again", lambda: show.dots() > 150)
show.key("+")
show.wait("plus is faster", lambda: "17 a second" in show.text())
show.key("-")
show.wait("minus is slower", lambda: "16 a second" in show.text())
show.key(" ")
show.wait("space goes on", lambda: "paused" not in show.text())
show.key("?")
show.wait("? says where we are", lambda: "playing" in show.text())
for _ in range(200):  # a held key is not a closed terminal
    show.key("l")
    show.key("h")
    time.sleep(0.02)
show.wait("held keys do no harm", lambda: show.pty.isalive() and show.dots() > 20)
show.key("r")
show.wait("r starts again", lambda: "1908" in show.text())
show.key("q")
show.leaves("q leaves")

print("--- the end of the film, 80x24")
show = Show("--from", "104", cols=80, rows=24)
show.wait("the end card", lambda: "drawn and filmed by Émile Cohl" in show.text())
show.key(" ")
show.wait("space shows it again", lambda: "space  , ." in show.text() or "space pause" in show.text())
show.key("\x1b")
show.leaves("Esc leaves")

print("--- colors")
for name, settings, yes, no in (
        ("24-bit", {}, r"38;2;", r"38;5;"),
        ("256", {"COLORTERM": None}, r"38;5;", r"38;2;"),
        ("none", {"NO_COLOR": "1"}, r"\x1b\[", r"[34]8;[25];")):
    show = Show("--from", "76", **settings)
    show.wait(f"{name}: a picture", lambda: show.dots() > 150)
    if not WINDOWS and not (re.search(yes, show.raw) and not re.search(no, show.raw)):
        show.fail(f"{name}: other colors than asked for")
    if WINDOWS:  # the console translates them, so look at what it shows
        wanted = {"24-bit": "Colours::True", "256": "Palette", "none": "Plain"}[name].split("::")[-1]
        if not re.search(rf"start 100x30 {wanted}", show.logged()):
            show.fail(f"{name}: other colors than asked for")
    with show.lock:
        print("         on the screen:", sorted({cell.fg for row in range(30) for cell in show.screen.buffer[row].values()}))
    show.key("\x03")
    show.leaves("Ctrl+C leaves")


def left_behind():
    """Whether a program of ours still runs."""
    if WINDOWS:
        name = os.path.basename(program)
        return name in subprocess.run(["tasklist", "/fi", f"imagename eq {name}"], capture_output=True, text=True).stdout
    found = subprocess.run(["ps", "-axo", "pid=,stat=,command="], capture_output=True, text=True).stdout
    return any(program in line and "play-check" not in line and not line.split()[1].startswith("Z")
               for line in found.splitlines())


def is_gone(what):
    end = time.time() + 5
    while left_behind():
        if time.time() > end:
            sys.exit(f"FAILED   {what}: it stayed behind")
        time.sleep(0.05)
    print(f"ok       {what}: nothing stays behind")


print("--- signals, and a terminal that is closed")
is_gone("so far")
if WINDOWS:
    show = Show("--from", "20")
    show.wait("a picture", lambda: show.dots() > 100)
    assert left_behind(), "the check itself does not see the program"
    pty, show.pty = show.pty, None
    pty.close(force=False)
    del pty
    gc.collect()
    is_gone("closed while it plays")
else:
    for name in ("SIGTERM", "SIGHUP", "SIGINT"):
        show = Show("--from", "20")
        show.wait("a picture", lambda: show.dots() > 100)
        os.kill(show.pty.pid, getattr(signal, name))
        show.leaves(f"{name} ends it")
    import fcntl
    import pty
    import select
    import struct
    import termios

    def start(deaf=False, cols=100, rows=30):
        """The program with a terminal of its own, as a window gives it one."""
        pid, fd = pty.fork()
        if pid == 0:
            if deaf:
                signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGHUP})
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
            os.execve(program, [program, "--from", "20"], base)
        return pid, fd

    def look(fd, seconds):
        end, got = time.time() + seconds, 0
        while time.time() < end:
            if select.select([fd], [], [], 0.05)[0]:
                got += len(os.read(fd, 65536))
        return got

    def ended(pid, what):
        end = time.time() + 5
        while time.time() < end:
            done, status = os.waitpid(pid, os.WNOHANG)
            if done:
                print(f"ok       {what}: gone after {5 - (end - time.time()):.2f} s, status {status}")
                return
            time.sleep(0.02)
        os.kill(pid, signal.SIGKILL)
        sys.exit(f"FAILED   {what}: it stayed behind")

    for what, keys, deaf in (("closed while it plays", b"", False), ("closed in a pause", b" ", False),
                               ("closed without a signal", b"", True),
                             ("closed in a pause without a signal", b" ", True)):
        for moment in (1.0, 1.23, 1.51):
            pid, fd = start(deaf)
            assert look(fd, moment) > 1000, "it drew nothing"
            os.write(fd, keys)
            look(fd, 0.3)
            os.close(fd)
            ended(pid, what)
    pid, fd = start(cols=300, rows=90)
    time.sleep(4)  # nobody reads, so it is stuck in writing
    os.kill(pid, signal.SIGTERM)
    if sys.platform == "darwin":  # macOS itself holds a process until its output is read
        time.sleep(2)
        os.close(fd)
    ended(pid, "a signal while the terminal does not listen")
    if sys.platform != "darwin":
        os.close(fd)
is_gone("after all of it")
print("all right")

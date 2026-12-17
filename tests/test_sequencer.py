"""Run: .venv\\Scripts\\python tests\\test_sequencer.py
Uses a fake ESP32 link (replies 'DONE' asynchronously) and a fake camera to
verify ordering rules: no move before the previous photo is saved, countdown
4-3-2-1-CAPTURE, file naming, pause/resume, stop, timeout, error handling."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QObject, QTimer, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import AppConfig, Preset, ProtocolConfig  # noqa: E402
from app.motion import MotionController  # noqa: E402
from app.sequencer import Sequencer, State  # noqa: E402

app = QApplication([])


class FakeLink(QObject):
    line_received = Signal(str)
    line_sent = Signal(str)

    def __init__(self, reply="DONE", delay=40):
        super().__init__()
        self.is_open = True
        self.sent, self.reply, self.delay = [], reply, delay

    def send_line(self, text, eol):
        self.sent.append(text)
        if self.reply is not None:
            QTimer.singleShot(self.delay, lambda: self.line_received.emit(self.reply))
        return True


class FakeCamera:
    running = True

    def __init__(self, events):
        self.events, self.ok = events, True

    def capture(self, path, fmt):
        self.events.append(("photo", path.name))
        if not self.ok:
            return False, "boom"
        path.write_bytes(b"x")
        return True, str(path)


def make(reply="DONE", countdown=2, link_delay=40):
    cfg = AppConfig()
    cfg.save_folder = tempfile.mkdtemp()
    cfg.countdown_start = countdown
    cfg.post_capture_delay_s = 0.05
    cfg.protocol = ProtocolConfig(number_mode=False, move_template="MOVE {j1:.0f} {j2:.0f}", done_pattern=r"^DONE$",
                                  error_pattern=r"^ERR", move_timeout_s=0.5, settle_ms=10,
                                  stop_command="STOP", home_command="HOME")
    a, b, c = Preset("Preset A", [1, 2, 0, 0, 0, 0]), Preset("Preset B", [3, 4, 0, 0, 0, 0]), \
        Preset("Preset C", [5, 6, 0, 0, 0, 0])
    cfg.presets = [a, b, c]
    cfg.play_modes[0].steps = [a.id, c.id, b.id]
    link = FakeLink(reply, link_delay)
    events = []
    link.line_sent.connect(lambda s: events.append(("move", s)))
    orig = link.send_line

    def send(text, eol):
        events.append(("move", text))
        return orig(text, eol)
    link.send_line = send
    motion = MotionController(link, lambda: cfg.protocol)
    cam = FakeCamera(events)
    seq = Sequencer(cfg, motion, cam)
    seq.countdown_tick.connect(lambda n: events.append(("tick", n)))
    return cfg, link, motion, cam, seq, events


def run_until(seq, states, limit_ms=15000):
    loop_timer = QTimer(singleShot=True)
    loop_timer.start(limit_ms)
    while seq.state not in states and loop_timer.isActive():
        app.processEvents()
    assert seq.state in states, f"stuck in {seq.state}"


def test_full_run():
    cfg, link, motion, cam, seq, ev = make()
    ok, why = seq.start(0, True)
    assert ok, why
    run_until(seq, {State.FINISHED})
    kinds = [e for e in ev if e[0] in ("move", "photo")]
    assert [k[0] for k in kinds] == ["move", "photo"] * 3 + ["move"], kinds   # + home at the end
    assert kinds[-1] == ("move", "HOME"), kinds[-1]
    kinds = kinds[:-1]                                                  # strict alternation before home
    assert [k[1] for k in kinds if k[0] == "move"] == ["MOVE 1 2", "MOVE 5 6", "MOVE 3 4"]
    assert [k[1] for k in kinds if k[0] == "photo"] == [
        "Play1_PresetA_001.jpg", "Play1_PresetC_001.jpg", "Play1_PresetB_001.jpg"]
    ticks = [e[1] for e in ev if e[0] == "tick" and e[1] >= 0][:3]
    assert ticks == [2, 1, 0], ticks
    print("full run OK")


def test_numbering():
    cfg, link, motion, cam, seq, ev = make()
    seq.start(0, True)
    run_until(seq, {State.FINISHED})
    seq.start(0, True)
    run_until(seq, {State.FINISHED})
    names = sorted(p.name for p in Path(cfg.save_folder).iterdir())
    assert "Play1_PresetA_002.jpg" in names and "Play1_PresetA_001.jpg" in names, names
    print("numbering OK")


def test_timeout_and_error():
    cfg, link, motion, cam, seq, ev = make(reply=None)
    errs = []
    seq.failed.connect(errs.append)
    seq.start(0, True)
    run_until(seq, {State.ERROR})
    assert "Timeout" in errs[0] and not any(e[0] == "photo" for e in ev)
    cfg, link, motion, cam, seq, ev = make(reply="ERR 7")
    errs = []
    seq.failed.connect(errs.append)
    seq.start(0, True)
    run_until(seq, {State.ERROR})
    assert "ERR 7" in errs[0] and not any(e[0] == "photo" for e in ev)
    print("timeout/error OK")


def test_camera_failure_blocks_next_move():
    cfg, link, motion, cam, seq, ev = make()
    cam.ok = False
    seq.start(0, True)
    run_until(seq, {State.ERROR})
    assert [e[0] for e in ev if e[0] in ("move", "photo")] == ["move", "photo"]
    print("camera failure OK")


def test_pause_resume_stop():
    cfg, link, motion, cam, seq, ev = make(countdown=3)
    seq.start(0, True)
    while not any(e == ("tick", 2) for e in ev):
        app.processEvents()
    seq.pause()
    assert seq.state == State.PAUSED
    n_photos = sum(1 for e in ev if e[0] == "photo")
    t = QTimer(singleShot=True)
    t.start(1500)
    while t.isActive():
        app.processEvents()
    assert sum(1 for e in ev if e[0] == "photo") == n_photos        # frozen
    seq.resume()
    run_until(seq, {State.FINISHED})
    # stop mid-run sends the stop command and ends in IDLE
    cfg, link, motion, cam, seq, ev = make(link_delay=300)
    seq.start(0, True)
    t = QTimer(singleShot=True)
    t.start(100)
    while t.isActive():
        app.processEvents()
    seq.stop()
    assert seq.state == State.IDLE and link.sent[-1] == "STOP", link.sent
    print("pause/resume/stop OK")


def test_default_template_matches_user_format():
    from app.config import DEFAULT_MOVE_TEMPLATE
    got = ProtocolConfig(number_mode=False, move_template=DEFAULT_MOVE_TEMPLATE).format_move([90, 45.5, 0, 10, 20, 30], "x")
    assert got == "j1 90 j2 45.5 j3 0 j4 10 j5 20 j6 30", got
    print("user move format OK")


def test_home_not_sent_when_disabled_and_required_when_enabled():
    cfg, link, motion, cam, seq, ev = make()
    cfg.return_home = False
    seq.start(0, True)
    run_until(seq, {State.FINISHED})
    assert ("move", "HOME") not in ev
    cfg, link, motion, cam, seq, ev = make()
    cfg.protocol.home_command = ""
    ok, why = seq.start(0, True)
    assert not ok and "Home command" in why
    print("home option OK")


def test_unconfigured_protocol_blocks():
    cfg, link, motion, cam, seq, ev = make()
    cfg.protocol = ProtocolConfig(number_mode=False, done_pattern="")
    ok, why = seq.start(0, True)
    assert not ok and "empty" in why
    print("unconfigured protocol blocked OK")


def test_move_gate():
    cfg, link, motion, cam, seq, ev = make(link_delay=200)
    assert motion.start_move([0] * 6, "x")[0]
    ok, why = motion.start_move([1] * 6, "y")
    assert not ok and "still moving" in why
    print("no colliding moves OK")


def test_number_mode():
    cfg, link, motion, cam, seq, ev = make(reply=None)
    cfg.protocol.number_mode = True
    cfg.protocol.number_interval_s = 0.2
    ok, why = seq.start(0, True)
    assert ok, why
    run_until(seq, {State.FINISHED})
    sent = [e[1] for e in ev if e[0] == "move"]
    assert sent == ["1", "2", "3", "HOME"], sent   # numbers, then the home command
    print("number mode OK")


def test_post_capture_delay_silent():
    import time
    cfg, link, motion, cam, seq, ev = make(countdown=1)
    cfg.post_capture_delay_s = 0.4
    stamps = []
    seq.photo_saved.connect(lambda *a: stamps.append(("photo", time.monotonic())))
    link.line_sent.connect(lambda s: None)
    orig = link.send_line
    def send(text, eol):
        stamps.append(("move", time.monotonic()))
        return orig(text, eol)
    link.send_line = send
    ticks_after_photo = []
    seq.countdown_tick.connect(lambda n: ticks_after_photo.append(n) if stamps and stamps[-1][0] == "photo" and n >= 0 else None)
    ok, why = seq.start(0, True)
    assert ok, why
    run_until(seq, {State.FINISHED})
    for i, (kind, t) in enumerate(stamps):
        if kind == "photo" and i + 1 < len(stamps):
            assert stamps[i + 1][1] - t >= 0.38, "next command came too early after a photo"
    assert ticks_after_photo == [], "nothing may be counted/shown during the silent pause"
    print("silent post-capture delay OK")


def test_number_mode_random():
    cfg, link, motion, cam, seq, ev = make(reply=None, countdown=1)
    cfg.protocol.number_mode = True
    cfg.protocol.number_interval_s = 0.05
    cfg.play_modes[0].steps = []
    orders = []
    for _ in range(3):
        del ev[:]
        ok, why = seq.start(0, True)
        assert ok, why
        run_until(seq, {State.FINISHED}, limit_ms=30000)
        sent = [e[1] for e in ev if e[0] == "move"]
        assert sent[-1] == "HOME" and sorted(map(int, sent[:-1])) == list(range(1, 11)), sent
        orders.append(tuple(sent[:-1]))
    assert len(set(orders)) > 1, "three runs gave the same order"
    print("number mode random OK")


def test_number_mode_without_presets():
    cfg, link, motion, cam, seq, ev = make(reply=None, countdown=1)
    cfg.protocol.number_mode = True
    cfg.protocol.number_interval_s = 0.05
    cfg.protocol.number_random = False
    cfg.play_modes[0].steps = []          # presets live on the ESP32
    ok, why = seq.start(0, True)
    assert ok, why
    run_until(seq, {State.FINISHED}, limit_ms=30000)
    sent = [e[1] for e in ev if e[0] == "move"]
    assert sent == [str(i) for i in range(1, 11)] + ["HOME"], sent
    print("number mode without presets OK")


if __name__ == "__main__":
    for fn in [v for k, v in sorted(globals().items()) if k.startswith("test_")]:
        fn()
    print("ALL PASSED")

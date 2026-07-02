"""Get Up — menu bar reminder to move and toggle standing desk."""

import random
import subprocess
from collections import deque
from datetime import datetime, timedelta

import rumps
from AppKit import (
    NSBackingStoreBuffered,
    NSButton,
    NSColor,
    NSFont,
    NSMakeRect,
    NSPanel,
    NSScreen,
    NSScreenSaverWindowLevel,
    NSTextField,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorFullScreenAuxiliary,
    NSWindowCollectionBehaviorIgnoresCycle,
    NSWindowCollectionBehaviorStationary,
    NSWindowStyleMaskClosable,
    NSWindowStyleMaskTitled,
)
from Foundation import NSObject

EXERCISE_INTERVAL_MIN = 60
EXERCISE_OFFSET_MIN = 0   # fires at XX:00 of every hour
STAND_INTERVAL_MIN = 30
STAND_OFFSET_MIN = 15     # fires at XX:15 and XX:45 (avoids clashing with exercise)
CHECK_INTERVAL_SEC = 1
HISTORY_SIZE = 10

# Active hours — reminders only fire in [ACTIVE_START_HOUR, ACTIVE_END_HOUR).
# 8am to 7pm = 8 to 19.
ACTIVE_START_HOUR = 8
ACTIVE_END_HOUR = 19

EXERCISES = [
    "Do 10 push-ups",
    "Do 10 squats",
    "Hold a 30-second plank",
    "Do 10 lunges on each leg",
    "Do 15 calf raises",
    "Roll your shoulders 10 times each direction",
    "Slow neck stretches — both sides, hold 15s each",
    "Touch your toes 10 times (slow)",
    "Do 15 wall push-ups",
    "Standing side bends — 10 each side",
    "Hip circles — 10 each direction",
    "Wrist + forearm stretch — 30s each side",
    "March in place for 30 seconds",
    "Reach for the sky, then forward fold — 5 rounds",
    "Doorway chest stretch — 30s each side",
]


def notify(title: str, message: str) -> None:
    """Fire a native macOS notification via osascript (no bundling needed)."""
    safe_title = title.replace('"', '\\"')
    safe_msg = message.replace('"', '\\"')
    script = f'display notification "{safe_msg}" with title "{safe_title}" sound name "Glass"'
    try:
        subprocess.run(["osascript", "-e", script], check=False)
    except Exception:
        pass


def alert(title: str, message: str) -> None:
    """Show a modal popup that must be dismissed."""
    rumps.alert(title=title, message=message, ok="Done")


def fmt_countdown(target: datetime) -> str:
    """Format a future datetime as a short remaining string.

    <1h  → '23m 14s'
    >=1h → '12h 34m'
    """
    delta = target - datetime.now()
    secs = max(0, int(delta.total_seconds()))
    if secs >= 3600:
        h, rem = divmod(secs, 3600)
        m = rem // 60
        return f"{h}h {m:02d}m"
    m, s = divmod(secs, 60)
    return f"{m}m {s:02d}s"


def fmt_short(target: datetime) -> str:
    """Compact form for the menu bar title — e.g. '23m', '2h', '<1m'."""
    delta = target - datetime.now()
    secs = max(0, int(delta.total_seconds()))
    if secs >= 3600:
        return f"{secs // 3600}h"
    m = secs // 60
    return f"{m}m" if m >= 1 else "<1m"


# Panel background colors per state.
IDLE_BG = NSColor.colorWithRed_green_blue_alpha_(0.12, 0.12, 0.14, 0.96)
EXERCISE_BG = NSColor.colorWithRed_green_blue_alpha_(0.96, 0.38, 0.10, 1.0)  # bright orange
STAND_BG = NSColor.colorWithRed_green_blue_alpha_(0.10, 0.55, 0.95, 1.0)     # bright blue


def _make_label(frame, size: float, bold: bool = False) -> "NSTextField":
    label = NSTextField.alloc().initWithFrame_(frame)
    label.setStringValue_("")
    label.setBezeled_(False)
    label.setDrawsBackground_(False)
    label.setEditable_(False)
    label.setSelectable_(False)
    label.setTextColor_(NSColor.whiteColor())
    font = NSFont.boldSystemFontOfSize_(size) if bold else NSFont.systemFontOfSize_(size)
    label.setFont_(font)
    return label


class _ButtonHandler(NSObject):
    """Tiny NSObject so an NSButton can call back into Python."""

    callback = None  # set after alloc().init()

    def click_(self, _sender):  # selector: click:
        if self.callback is not None:
            self.callback()


class FloatingPanel:
    """A small always-on-top panel showing live timer state and alert prompts."""

    WIDTH = 320
    HEIGHT = 260

    def __init__(self, on_done) -> None:
        style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
        self.panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, self.WIDTH, self.HEIGHT),
            style,
            NSBackingStoreBuffered,
            False,
        )
        self.panel.setTitle_("Get Up")
        self.panel.setLevel_(NSScreenSaverWindowLevel)
        self.panel.setReleasedWhenClosed_(False)
        self.panel.setHidesOnDeactivate_(False)
        self.panel.setCanHide_(False)
        self.panel.setBecomesKeyOnlyIfNeeded_(True)
        self.panel.setOpaque_(False)
        self.panel.setBackgroundColor_(IDLE_BG)
        self.panel.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorStationary
            | NSWindowCollectionBehaviorIgnoresCycle
            | NSWindowCollectionBehaviorFullScreenAuxiliary
        )

        content = self.panel.contentView()

        # Layout (origin is bottom-left in AppKit).
        pad = 14
        line_h = 20
        big_h = 44  # tall enough to wrap a 2-line action message
        col_w = self.WIDTH - 2 * pad
        y = self.HEIGHT - 32  # leave room for title bar

        self.lbl_exercise_head = _make_label(NSMakeRect(pad, y, col_w, line_h), 11, bold=True)
        self.lbl_exercise_head.setStringValue_("EXERCISE")
        content.addSubview_(self.lbl_exercise_head)
        y -= line_h

        self.lbl_exercise_count = _make_label(NSMakeRect(pad, y - big_h + line_h + 4, col_w, big_h), 16, bold=True)
        self.lbl_exercise_count.setUsesSingleLineMode_(False)
        self.lbl_exercise_count.cell().setWraps_(True)
        content.addSubview_(self.lbl_exercise_count)
        y -= big_h

        self.lbl_exercise_next = _make_label(NSMakeRect(pad, y, col_w, line_h), 12)
        content.addSubview_(self.lbl_exercise_next)
        y -= line_h + 10

        self.lbl_stand_head = _make_label(NSMakeRect(pad, y, col_w, line_h), 11, bold=True)
        self.lbl_stand_head.setStringValue_("DESK")
        content.addSubview_(self.lbl_stand_head)
        y -= line_h

        self.lbl_stand_count = _make_label(NSMakeRect(pad, y - big_h + line_h + 4, col_w, big_h), 16, bold=True)
        self.lbl_stand_count.setUsesSingleLineMode_(False)
        self.lbl_stand_count.cell().setWraps_(True)
        content.addSubview_(self.lbl_stand_count)
        y -= big_h

        self.lbl_posture = _make_label(NSMakeRect(pad, y, col_w, line_h), 12)
        content.addSubview_(self.lbl_posture)

        # "Continue" button — only visible when an alert is active.
        self._handler = _ButtonHandler.alloc().init()
        self._handler.callback = on_done
        btn_w, btn_h = 200, 32
        self.button = NSButton.alloc().initWithFrame_(
            NSMakeRect((self.WIDTH - btn_w) / 2, 14, btn_w, btn_h)
        )
        self.button.setTitle_("Continue")
        self.button.setBezelStyle_(1)  # NSBezelStyleRounded
        self.button.setTarget_(self._handler)
        self.button.setAction_("click:")
        self.button.setHidden_(True)
        content.addSubview_(self.button)

        self._alert_state: str | None = None
        self._alert_action: str = ""

        self._apply_label_colors_for_idle()
        self._position_top_right()

    def _apply_label_colors_for_idle(self) -> None:
        # Headers slightly muted; everything else white.
        muted = NSColor.colorWithWhite_alpha_(1.0, 0.6)
        self.lbl_exercise_head.setTextColor_(muted)
        self.lbl_stand_head.setTextColor_(muted)

    def _apply_label_colors_for_alert(self) -> None:
        # On bright backgrounds, push headers to fully white for legibility.
        white = NSColor.whiteColor()
        self.lbl_exercise_head.setTextColor_(white)
        self.lbl_stand_head.setTextColor_(white)

    def _position_top_right(self) -> None:
        screen = NSScreen.mainScreen().visibleFrame()
        frame = self.panel.frame()
        x = screen.origin.x + screen.size.width - frame.size.width - 24
        y = screen.origin.y + screen.size.height - frame.size.height - 24
        self.panel.setFrameOrigin_((x, y))

    def show(self) -> None:
        self.panel.orderFrontRegardless()

    def hide(self) -> None:
        self.panel.orderOut_(None)

    def set_alert(self, state: str | None, action_text: str = "") -> None:
        """state: 'exercise', 'stand', or None for idle."""
        self._alert_state = state
        self._alert_action = action_text
        if state == "exercise":
            self.panel.setBackgroundColor_(EXERCISE_BG)
            self.button.setTitle_("I did it — continue")
            self.button.setHidden_(False)
            self._apply_label_colors_for_alert()
        elif state == "stand":
            self.panel.setBackgroundColor_(STAND_BG)
            self.button.setTitle_("Done — continue")
            self.button.setHidden_(False)
            self._apply_label_colors_for_alert()
        else:
            self.panel.setBackgroundColor_(IDLE_BG)
            self.button.setHidden_(True)
            self._apply_label_colors_for_idle()
        self.show()

    def update(
        self,
        exercise_count: str,
        next_exercise: str,
        stand_count: str,
        posture: str,
    ) -> None:
        if self._alert_state == "exercise":
            self.lbl_exercise_count.setStringValue_(self._alert_action)
            self.lbl_exercise_next.setStringValue_("→ click below when done")
        else:
            self.lbl_exercise_count.setStringValue_(exercise_count)
            self.lbl_exercise_next.setStringValue_(next_exercise)

        if self._alert_state == "stand":
            self.lbl_stand_count.setStringValue_(self._alert_action)
            self.lbl_posture.setStringValue_("→ click below when done")
        else:
            self.lbl_stand_count.setStringValue_(stand_count)
            self.lbl_posture.setStringValue_(posture)


def next_aligned(interval_min: int, offset_min: int, now: datetime) -> datetime:
    """Next datetime strictly after `now` that lies on a wall-clock anchor.

    Anchors are at `offset_min + k*interval_min` minutes after midnight.
    Example: interval=60, offset=0 → :00 of each hour.
             interval=30, offset=15 → :15 and :45 of each hour.
    """
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    interval_sec = interval_min * 60
    elapsed_sec = (now - midnight).total_seconds() - offset_min * 60
    next_idx = int(elapsed_sec // interval_sec) + 1
    return midnight + timedelta(seconds=next_idx * interval_sec + offset_min * 60)


def in_active_hours(dt: datetime) -> bool:
    """True if `dt` is within the active reminder window."""
    h = dt.hour
    if ACTIVE_START_HOUR < ACTIVE_END_HOUR:
        return ACTIVE_START_HOUR <= h < ACTIVE_END_HOUR
    # Wrap-around window (e.g. 22 to 6).
    return h >= ACTIVE_START_HOUR or h < ACTIVE_END_HOUR


def next_active_aligned(interval_min: int, offset_min: int, now: datetime) -> datetime:
    """Like `next_aligned`, but skips anchors that fall outside active hours."""
    candidate = next_aligned(interval_min, offset_min, now)
    for _ in range(48):  # safety bound — at worst a couple of days
        if in_active_hours(candidate):
            return candidate
        # Jump to the next active-window start, then re-align from just before it.
        if candidate.hour < ACTIVE_START_HOUR:
            target = candidate.replace(hour=ACTIVE_START_HOUR, minute=0, second=0, microsecond=0)
        else:
            next_day = candidate + timedelta(days=1)
            target = next_day.replace(hour=ACTIVE_START_HOUR, minute=0, second=0, microsecond=0)
        candidate = next_aligned(interval_min, offset_min, target - timedelta(seconds=1))
    return candidate


def pick_different(previous: str | None) -> str:
    """Pick a random exercise that isn't the same as the previous one."""
    if previous is None or len(EXERCISES) < 2:
        return random.choice(EXERCISES)
    choice = random.choice(EXERCISES)
    while choice == previous:
        choice = random.choice(EXERCISES)
    return choice


class GetUpApp(rumps.App):
    def __init__(self) -> None:
        super().__init__("🏃", quit_button=None)

        now = datetime.now()
        self.next_exercise = next_active_aligned(EXERCISE_INTERVAL_MIN, EXERCISE_OFFSET_MIN, now)
        self.next_stand = next_active_aligned(STAND_INTERVAL_MIN, STAND_OFFSET_MIN, now)
        self.upcoming_exercise = pick_different(None)
        self.last_exercise: str | None = None
        self.standing = False
        self.paused = False
        self.history: deque[str] = deque(maxlen=HISTORY_SIZE)
        self.pending_alerts: list[tuple[str, str]] = []  # FIFO of (kind, action_text)

        # --- exercise section ---
        self.mi_exercise_in = rumps.MenuItem("⏱  Exercise in: --")
        self.mi_exercise_next = rumps.MenuItem("💪  Next: --")
        self.mi_exercise_skip = rumps.MenuItem("↻  Skip / re-roll", callback=self.reroll_exercise)
        self.mi_exercise_now = rumps.MenuItem("▶  Trigger exercise now", callback=self.trigger_exercise)

        # --- stand section ---
        self.mi_stand_in = rumps.MenuItem("⏱  Stand toggle in: --")
        self.mi_posture = rumps.MenuItem("🪑  Currently: sitting")
        self.mi_stand_now = rumps.MenuItem("▶  Trigger stand toggle now", callback=self.trigger_stand)

        # --- history submenu (seed a placeholder so the underlying NSMenu exists) ---
        self.history_menu = rumps.MenuItem("📜  Recent")
        self.history_menu.add(rumps.MenuItem("(nothing yet)"))

        # --- controls ---
        self.mi_pause = rumps.MenuItem("Pause", callback=self.toggle_pause)
        self.mi_show_panel = rumps.MenuItem("Show panel", callback=self.show_panel)

        self.menu = [
            self.mi_exercise_in,
            self.mi_exercise_next,
            self.mi_exercise_skip,
            self.mi_exercise_now,
            None,
            self.mi_stand_in,
            self.mi_posture,
            self.mi_stand_now,
            None,
            self.history_menu,
            None,
            self.mi_show_panel,
            self.mi_pause,
            rumps.MenuItem("Quit", callback=rumps.quit_application),
        ]

        # Floating panel — built and shown at startup.
        self.panel = FloatingPanel(on_done=self.on_alert_done)
        self.panel.show()
        self.refresh_status()

    # ----- timer -----
    @rumps.timer(CHECK_INTERVAL_SEC)
    def tick(self, _sender) -> None:
        if self.paused:
            return
        now = datetime.now()
        if now >= self.next_exercise:
            self.fire_exercise()
        if now >= self.next_stand:
            self.fire_stand()
        self.refresh_status()

    # ----- actions -----
    def fire_exercise(self) -> None:
        exercise = self.upcoming_exercise
        self.last_exercise = exercise
        self.upcoming_exercise = pick_different(exercise)
        self.next_exercise = next_active_aligned(EXERCISE_INTERVAL_MIN, EXERCISE_OFFSET_MIN, datetime.now())
        self.log_event(f"💪 {exercise}")
        notify("Get Up — move!", exercise)
        self.queue_alert("exercise", exercise)
        self.refresh_status()

    def fire_stand(self) -> None:
        self.standing = not self.standing
        action = "Stand up" if self.standing else "Sit down"
        self.next_stand = next_active_aligned(STAND_INTERVAL_MIN, STAND_OFFSET_MIN, datetime.now())
        self.log_event(f"🪑 {action}")
        notify("Get Up — desk", action)
        self.queue_alert("stand", action)
        self.refresh_status()

    def queue_alert(self, kind: str, action_text: str) -> None:
        self.pending_alerts.append((kind, action_text))
        self.show_current_alert()

    def show_current_alert(self) -> None:
        if self.pending_alerts:
            kind, action_text = self.pending_alerts[0]
            self.panel.set_alert(kind, action_text)
        else:
            self.panel.set_alert(None)
        self.refresh_status()

    def on_alert_done(self) -> None:
        if self.pending_alerts:
            self.pending_alerts.pop(0)
        self.show_current_alert()

    def reroll_exercise(self, _sender) -> None:
        self.upcoming_exercise = pick_different(self.upcoming_exercise)
        self.refresh_status()

    def show_panel(self, _sender) -> None:
        self.panel.show()

    def trigger_exercise(self, _sender) -> None:
        self.fire_exercise()

    def trigger_stand(self, _sender) -> None:
        self.fire_stand()

    def toggle_pause(self, _sender) -> None:
        self.paused = not self.paused
        self.mi_pause.title = "Resume" if self.paused else "Pause"
        if not self.paused:
            now = datetime.now()
            self.next_exercise = next_active_aligned(EXERCISE_INTERVAL_MIN, EXERCISE_OFFSET_MIN, now)
            self.next_stand = next_active_aligned(STAND_INTERVAL_MIN, STAND_OFFSET_MIN, now)
        self.refresh_status()

    # ----- ui helpers -----
    def log_event(self, label: str) -> None:
        stamp = datetime.now().strftime("%H:%M")
        self.history.appendleft(f"{stamp}  {label}")
        self.rebuild_history_menu()

    def rebuild_history_menu(self) -> None:
        self.history_menu.clear()
        if not self.history:
            self.history_menu.add(rumps.MenuItem("(nothing yet)"))
            return
        for entry in self.history:
            self.history_menu.add(rumps.MenuItem(entry))

    def refresh_status(self) -> None:
        posture = "standing" if self.standing else "sitting"
        next_posture = "sit down" if self.standing else "stand up"
        quiet = not in_active_hours(datetime.now())

        if self.paused:
            self.title = "🏃 ⏸"
            self.mi_exercise_in.title = "⏱  Exercise in: paused"
            self.mi_stand_in.title = "⏱  Stand toggle in: paused"
            ex_count = "paused"
            stand_count = "paused"
        elif quiet:
            self.title = "🏃 💤"
            resumes_at = f"{ACTIVE_START_HOUR:02d}:00"
            ex_count = f"off — resumes {resumes_at}"
            stand_count = f"off — resumes {resumes_at}"
            self.mi_exercise_in.title = f"⏱  Exercise: off until {resumes_at}"
            self.mi_stand_in.title = f"⏱  Stand toggle: off until {resumes_at}"
        else:
            soonest = min(self.next_exercise, self.next_stand)
            self.title = f"🏃 {fmt_short(soonest)}"
            ex_count = fmt_countdown(self.next_exercise)
            stand_count = fmt_countdown(self.next_stand)
            self.mi_exercise_in.title = f"⏱  Exercise in: {ex_count}"
            self.mi_stand_in.title = f"⏱  Stand toggle in: {stand_count}"

        self.mi_exercise_next.title = f"💪  Next: {self.upcoming_exercise}"
        self.mi_posture.title = f"🪑  Currently: {posture} → {next_posture}"

        if hasattr(self, "panel"):
            self.panel.update(
                exercise_count=ex_count,
                next_exercise=f"Next: {self.upcoming_exercise}",
                stand_count=stand_count,
                posture=f"{posture.capitalize()} → next: {next_posture}",
            )


if __name__ == "__main__":
    GetUpApp().run()

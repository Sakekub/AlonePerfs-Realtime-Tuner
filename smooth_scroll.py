"""Small, local wheel controller for zero-origin Tk canvases."""
import math
import time


class PixelScroll:
    """One target and at most one scheduled frame per viewport.

    A wheel detent is 120 units on Windows. Precision devices often send
    many smaller deltas. Keep sub-pixel remainders and clamp at both edges.
    Native scrollbar drags take over immediately, without easing.
    """
    def __init__(self, canvas, step, changed=None):
        self.canvas = canvas
        self.step = max(1, round(step))
        self.changed = changed
        self.job = None
        self.target = None
        self.remainder = 0.
        self.last = 0.
        canvas.configure(yscrollincrement=1)
        for seq in ("<Unmap>", "<Destroy>", "<Configure>"):
            canvas.bind(seq, self.stop, add="+")

    def bind_wheel(self, *widgets):
        for widget in widgets:
            for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(seq, self.wheel)

    def stop(self, event=None):
        if self.job is not None:
            self.canvas.after_cancel(self.job)
        self.job = self.target = None
        self.remainder = 0.

    def wheel(self, event):
        button = getattr(event, "num", None)
        steps = -1 if button == 4 else 1 if button == 5 else -event.delta / 120.
        if steps:
            self.scroll(steps)
        return "break"

    def _bottom(self):
        c = self.canvas
        region = c.tk.splitlist(c.cget("scrollregion"))
        return max(0, round(float(region[3])) - c.winfo_height()) if region else 0

    def scroll(self, steps):
        bottom = self._bottom()
        if not bottom or not steps:
            return
        here = self.canvas.canvasy(0)
        # A direction change should not coast through queued wheel events.
        if self.target is None or (self.target - here) * steps < 0:
            self.target = here
        raw = min(bottom, max(0, self.target + self.remainder + steps * self.step))
        self.target = round(raw)
        self.remainder = raw - self.target
        if self.target == here:
            if self.job is not None:
                self.canvas.after_cancel(self.job)
            self.job = self.target = None
        elif self.job is None:
            self.last = time.monotonic()
            self.job = self.canvas.after(1, self._frame)

    def _frame(self):
        self.job = None
        c = self.canvas
        now = time.monotonic()
        elapsed = max(.005, now - self.last)
        self.last = now
        self.target = min(self.target, self._bottom())
        distance = self.target - round(c.canvasy(0))
        if not distance:
            self.target = None
            return
        # Time-based easing keeps the duration stable under live graph load.
        step = math.ceil(abs(distance) * (1 - math.exp(-elapsed / .032)))
        c.yview_scroll(step if distance > 0 else -step, "units")
        if self.changed:
            self.changed()
        if step < abs(distance):
            self.job = c.after(12, self._frame)
        else:
            self.target = None

    def command(self, *args):
        """Pass the thumb position straight through. Keep arrow steps usable."""
        self.stop()
        if len(args) == 3 and args[0] == "scroll" and args[2] == "units":
            args = ("scroll", int(args[1]) * self.step, "units")
        self.canvas.yview(*args)
        if self.changed:
            self.changed()

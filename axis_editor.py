"""Local drafts and validation for the two breakpoint grids."""
import math
from axis_model import strictly_ascending


def number(v):
    """Round trip current axes, including high-precision file definitions."""
    return str(int(v)) if float(v).is_integer() and abs(v)<1e14 else str(v)


def parse(text):
    return [float(s) for s in text.replace(",", " ").split()]


class Breakpoints:
    def __init__(self, values):
        self.original = tuple(values)
        self.reset()

    def reset(self):
        self.text = [number(v) for v in self.original]
        self.validate()

    def validate(self):
        self.errors = {}
        self.values = []
        self.changed = set()
        for i, text in enumerate(self.text):
            try:
                v = float(text)
            except ValueError:
                v = math.nan
            if not math.isfinite(v) or v < 0:
                self.errors[i] = "Enter a number of zero or higher"
                v = None
            elif i and self.values[-1] is not None and v <= self.values[-1]:
                prev = self.values[-1]
                if v == self.original[i] and prev != self.original[i-1]:
                    self.errors[i-1] = "Must be below " + number(v)
                else:
                    self.errors[i] = "Must be above " + number(prev)
            self.values.append(v)
            if v != self.original[i]:
                self.changed.add(i)

    def paste(self, text, start=None):
        try:
            values = parse(text)
        except ValueError:
            raise ValueError("Paste numbers separated by spaces, commas or tabs") from None
        if not values or any(not math.isfinite(v) or v<0 for v in values):
            raise ValueError("Paste nonnegative numbers only")
        n = len(self.text)
        if start is None and len(values) != n:
            raise ValueError(f"Paste all {n} points here, or select a cell to paste a range")
        if len(values) == n:
            start = 0
        if start < 0 or start + len(values) > n:
            raise ValueError("Pasted range extends past the last point")
        self.text[start:start+len(values)] = [number(v) for v in values]
        self.validate()
        return start

    def checked(self):
        return strictly_ascending(self.values, len(self.original))

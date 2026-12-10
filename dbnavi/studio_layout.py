"""Measured, local Tk layout helpers without source or model operations.

Tk remains optional for non-GUI entry points. Production code only reads the
display's existing scaling; synthetic diagnostics may set scaling before they
construct their disposable widgets.
"""
from __future__ import annotations

import math


REFERENCE_PIXELS_PER_POINT = 96 / 72
TREE_STYLE = 'Studio.Treeview'
TREE_FONT = ('TkDefaultFont', 10)
HEADING_FONT = ('TkDefaultFont', 10, 'bold')


def _positive(value):
    if type(value) not in (int, float):
        raise ValueError('Layout sizes must be positive finite numbers.')
    try:
        number = float(value)
    except (OverflowError, ValueError):
        raise ValueError('Layout sizes must be positive finite numbers.') from None
    if not math.isfinite(number) or number <= 0:
        raise ValueError('Layout sizes must be positive finite numbers.')
    return number


def _spacing(value):
    if type(value) in (int, float) and value == 0:
        return 0.0
    return _positive(value)


def scale_factor(root):
    """Return the current Tk pixels/point relative to the 96-DPI baseline."""
    try:
        scaling = float(root.tk.call('tk', 'scaling'))
    except (TypeError, ValueError, OverflowError):
        raise ValueError('Tk reported an invalid display scale.') from None
    if not math.isfinite(scaling) or scaling <= 0:
        raise ValueError('Tk reported an invalid display scale.')
    return scaling / REFERENCE_PIXELS_PER_POINT


def _scaled(value, factor):
    result = _positive(value) * factor
    if not math.isfinite(result):
        raise ValueError('Scaled layout size is invalid.')
    return max(1, math.floor(result + 0.5))


def pixels(root, base_px):
    """Round a positive baseline pixel size for the existing Tk scale."""
    return _scaled(base_px, scale_factor(root))


def configure_tree_style(root, ttk):
    """Configure only Studio's tree style, using its actual rendered font."""
    from tkinter import font

    measured = font.Font(root=root, font=TREE_FONT)
    line_space = int(measured.metrics('linespace'))
    if line_space < 1:
        raise ValueError('Tk reported invalid font metrics.')
    row_height = max(25, line_space + 2 * pixels(root, 3))
    style = ttk.Style(root)
    # A generated Font name dies with its Python owner. Keep durable descriptors
    # in the style; the temporary Font above is used only to measure them.
    style.configure(TREE_STYLE, font=TREE_FONT, rowheight=row_height)
    style.configure(TREE_STYLE + '.Heading', font=HEADING_FONT)
    return TREE_STYLE


def fit_window(root, *, preferred, minimum):
    """Bound initial/minimum sizes to the reported screen with spare margins.

    This is not Windows work-area or multi-monitor placement detection. No
    maximum size, window position, process awareness or Tk scale is changed.
    Return (initial_width, initial_height, minimum_width, minimum_height).
    """
    if (type(preferred) not in (tuple, list) or len(preferred) != 2
            or type(minimum) not in (tuple, list) or len(minimum) != 2):
        raise ValueError('Window sizes must contain width and height.')
    factor = scale_factor(root)
    wanted = tuple(_scaled(value, factor) for value in preferred)
    floors = tuple(_scaled(value, factor) for value in minimum)
    screen = (int(_positive(root.winfo_screenwidth())),
              int(_positive(root.winfo_screenheight())))
    available = (max(1, screen[0] - _scaled(32, factor)),
                 max(1, screen[1] - _scaled(80, factor)))
    floors = tuple(min(value, cap) for value, cap in zip(floors, available))
    wanted = tuple(min(max(value, floor), cap)
                   for value, floor, cap in zip(wanted, floors, available))
    root.minsize(*floors)
    root.geometry(f'{wanted[0]}x{wanted[1]}')
    return (*wanted, *floors)


class _IdleLayout:
    def __init__(self, owner):
        self.owner = owner
        self._pending = None
        self._closed = False
        self._bindings = []
        for sequence, callback in (('<Configure>', self.refresh),
                                   ('<<ThemeChanged>>', self.refresh),
                                   ('<Destroy>', self._destroyed)):
            identifier = owner.bind(sequence, callback, add='+')
            self._bindings.append((sequence, identifier))

    def refresh(self, event=None):
        if self._closed or (event is not None and event.widget is not self.owner):
            return
        if self._pending is None:
            self._pending = self.owner.after_idle(self._flush)

    def _flush(self):
        self._pending = None
        if not self._closed and self.owner.winfo_exists():
            self._layout()

    def _destroyed(self, event):
        if event.widget is self.owner:
            self.close()

    def close(self):
        """Stop layout callbacks without changing controls or their values."""
        if self._closed:
            return
        self._closed = True
        if self._pending is not None:
            try:
                self.owner.after_cancel(self._pending)
            except Exception:
                # The owning window may already be in its destruction callback.
                pass
            self._pending = None
        for sequence, identifier in self._bindings:
            try:
                self.owner.unbind(sequence, identifier)
            except Exception:
                pass
        self._bindings.clear()


def _insets(frame):
    """Read frame padding/borders in pixels; plain Tk frames have no padding."""
    try:
        values = frame.tk.splitlist(frame.cget('padding'))
        parts = [frame.winfo_pixels(value) for value in values]
    except Exception:
        parts = []
    if len(parts) == 1:
        left = top = right = bottom = parts[0]
    elif len(parts) == 2:
        left = right = parts[0]
        top = bottom = parts[1]
    elif len(parts) == 3:
        left, top, right = parts
        bottom = top
    elif len(parts) == 4:
        left, top, right, bottom = parts
    else:
        left = top = right = bottom = 0
    try:
        border = frame.winfo_pixels(frame.cget('borderwidth') or 0)
    except Exception:
        border = 0
    return max(0, left + right + 2 * border), max(0, top + bottom + 2 * border)


class FlowRow(_IdleLayout):
    """Wrap existing children into row containers without rebuilding controls.

    Owns the frame's grid layout. Its requested width is the widest control,
    rather than the sum, so an expanding parent can allocate a narrower width.
    Row containers avoid shared grid-column widths distorting unequal rows.
    The controls keep their original parent, state, values and commands.
    """
    def __init__(self, frame, widgets, *, gap=5):
        from tkinter import ttk

        self.frame = frame
        self.widgets = tuple(widgets)
        if len(set(self.widgets)) != len(self.widgets) or any(
                widget.master is not frame for widget in self.widgets):
            raise ValueError('Flow controls must be distinct children of their frame.')
        self.gap = _spacing(gap)
        self._row_factory = ttk.Frame
        self._rows = []
        self._signature = None
        frame.grid_propagate(False)
        frame.columnconfigure(0, weight=1)
        super().__init__(frame)
        self.refresh()

    def _layout(self):
        live = tuple(widget for widget in self.widgets if widget.winfo_exists())
        gap = 0 if not self.gap else pixels(self.frame, self.gap)
        horizontal, vertical = _insets(self.frame)
        sizes = tuple((max(1, widget.winfo_reqwidth()), max(1, widget.winfo_reqheight()))
                      for widget in live)
        minimum_width = max((width for width, _ in sizes), default=1)
        width = max(1, self.frame.winfo_width() - horizontal)
        if self.frame.winfo_width() <= 1:
            width = minimum_width
        signature = (live, sizes, width, gap, horizontal, vertical)
        if signature == self._signature:
            return
        self._signature = signature
        rows = []
        current = []
        occupied = 0
        for widget, (wanted_width, wanted_height) in zip(live, sizes):
            if current and occupied + gap + wanted_width > width:
                rows.append(current)
                current, occupied = [], 0
            if current:
                occupied += gap
            current.append((widget, wanted_width, wanted_height))
            occupied += wanted_width
        if current:
            rows.append(current)
        while len(self._rows) < len(rows):
            self._rows.append(self._row_factory(self.frame))
        for row_index, row in enumerate(rows):
            container = self._rows[row_index]
            container.grid(row=row_index, column=0, sticky='ew',
                           pady=(0, gap if row_index + 1 < len(rows) else 0))
            for column, (widget, _, _) in enumerate(row):
                widget.grid(in_=container, row=0, column=column, sticky='w',
                            padx=(0, gap if column + 1 < len(row) else 0))
                # grid -in keeps the original parent. New row containers would
                # otherwise cover controls created earlier in stacking order.
                widget.lift(container)
        # Rehome all controls before removing obsolete row containers.
        for container in self._rows[len(rows):]:
            container.destroy()
        del self._rows[len(rows):]
        height = (sum(max(item[2] for item in row) for row in rows)
                  + max(0, len(rows) - 1) * gap + vertical)
        self.frame.configure(width=minimum_width + horizontal, height=max(1, height))


class _WrappedLabel(_IdleLayout):
    """Wrap a width-stretched label whose parent controls its allocation.

    Callers must use grid sticky='ew' or constrained pack fill='x'. Shrink-to-fit
    labels are unsuitable: their requested size must not determine the width
    from which their own wrapping is calculated. Padding is total horizontal
    spare space, not a per-side inset; padding=0 is suitable for stretched labels.
    """
    def __init__(self, label, padding):
        self.padding = _spacing(padding)
        super().__init__(label)
        self.refresh()

    def _layout(self):
        width = self.owner.winfo_width()
        if width <= 1:
            return
        padding = 0 if not self.padding else pixels(self.owner, self.padding)
        wrap = max(1, width - padding)
        if str(self.owner.cget('wraplength')) != str(wrap):
            self.owner.configure(wraplength=wrap)


def wrap_label(label, *, padding=8):
    """Adapt a width-stretched label to its own allocated width.

    Return a binding object with refresh()/close(); normal callers may ignore it.
    This helper changes only wraplength and preserves the label's text/state.
    """
    return _WrappedLabel(label, padding)

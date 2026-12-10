"""Local scroll containment for ordinary Studio forms and notebook views.

Tk is supplied by the caller. The helper only arranges widgets and scrolls its
own canvas; it never changes application values or installs global bindings.
"""
from __future__ import annotations


def visible_start(start, length, current, viewport, extent, margin=8):
    """Return a bounded viewport origin that reveals a target rectangle."""
    maximum = max(0, extent - viewport)
    current = min(maximum, max(0, current))
    if length + margin * 2 > viewport or start - margin < current:
        desired = start - margin
    elif start + length + margin > current + viewport:
        desired = start + length + margin - viewport
    else:
        desired = current
    return min(maximum, max(0, desired))


class ScrollArea:
    """One canvas with a grid-capable content frame and local scrollbars.

    ``bind_focus`` is called after child construction. ``reveal`` accepts an
    owned, mapped child and reveals it after pending geometry work settles.
    Calling ``bind_focus`` again registers any newly constructed children.
    """

    def __init__(self, parent, tk, ttk, *, padding=0, min_width=320):
        if type(min_width) is not int or min_width < 1:
            raise ValueError('Scroll content width must be a positive integer')
        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self.frame, borderwidth=0, highlightthickness=0,
                                takefocus=False)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.vertical = ttk.Scrollbar(self.frame, orient='vertical', command=self.canvas.yview)
        self.horizontal = ttk.Scrollbar(self.frame, orient='horizontal', command=self.canvas.xview)
        self.vertical.grid(row=0, column=1, sticky='ns')
        self.horizontal.grid(row=1, column=0, sticky='ew')
        self.canvas.configure(yscrollcommand=self.vertical.set, xscrollcommand=self.horizontal.set)
        self.content = ttk.Frame(self.canvas, padding=padding)
        self._window = self.canvas.create_window(0, 0, window=self.content, anchor='nw')
        self.min_width = min_width
        self._closed = False
        self._idle_id = None
        self._pending_target = None
        self._extent = None
        self._content_size = None
        self._viewport_size = None
        self._bindings = []
        self._watched = set()
        self._bind(self.canvas, '<Configure>', self._canvas_changed)
        self._bind(self.content, '<Configure>', self._content_changed)
        self._bind(self.frame, '<Destroy>', self._destroyed)
        self._schedule()

    def _bind(self, widget, sequence, callback):
        identifier = widget.bind(sequence, callback, add='+')
        self._bindings.append((widget, sequence, identifier))

    def _owns(self, widget):
        try:
            if widget is None or not widget.winfo_exists():
                return False
            if str(widget.winfo_toplevel()) != str(self.frame.winfo_toplevel()):
                return False
            current = widget
            while current is not None and current is not self.content:
                current = current.master
            return current is self.content
        except Exception:
            return False

    def _schedule(self, _event=None):
        if not self._closed and self._idle_id is None:
            self._idle_id = self.frame.after_idle(self._arrange)

    def _canvas_changed(self, event):
        size = (event.width, event.height)
        if size == self._viewport_size:
            return
        self._viewport_size = size
        try:
            focused = self.frame.focus_get()
        except Exception:
            focused = None
        if self._owns(focused):
            self._pending_target = focused
        self._schedule()

    def _content_changed(self, event):
        # Scrolling moves the content window without changing its size. That
        # must not schedule another reveal and undo an operator's scrollbar use.
        size = (event.width, event.height)
        if size != self._content_size:
            self._content_size = size
            self._schedule()

    def _arrange(self):
        self._idle_id = None
        if self._closed:
            return
        try:
            width = max(1, self.canvas.winfo_width(), self.min_width)
            height = max(1, self.canvas.winfo_height(), self.content.winfo_reqheight())
            size = (width, height)
            if size != self._extent:
                self._extent = size
                self.canvas.itemconfigure(self._window, width=width, height=height)
                self.canvas.configure(scrollregion=(0, 0, width, height))
            target = self._pending_target
            if target is None:
                return
            if not self._owns(target) or not target.winfo_viewable():
                self._pending_target = None
                return
            if (self.content.winfo_width(), self.content.winfo_height()) != size:
                # A single further idle pass observes the canvas-window resize.
                # Configure callbacks are coalesced with this request.
                self._schedule()
                return
            self._pending_target = None
            self._reveal_now(target)
        except Exception:
            # Widgets can disappear between a queued geometry/focus event and
            # this callback. A stale layout request must not become a UI error.
            self._pending_target = None

    def bind_focus(self):
        if self._closed:
            return
        pending = list(self.content.winfo_children())
        while pending:
            widget = pending.pop()
            if not self._owns(widget):
                continue
            pending.extend(widget.winfo_children())
            if widget not in self._watched:
                self._watched.add(widget)
                self._bind(widget, '<FocusIn>', self._focused)
                # Changes in an action row or a wrapped note can change the
                # body's requested height while its allocated size stays fixed.
                self._bind(widget, '<Configure>', self._schedule)
        self._schedule()

    def _focused(self, event):
        self.reveal(event.widget)

    def reveal(self, widget):
        if self._closed or not self._owns(widget):
            return False
        try:
            if not widget.winfo_viewable():
                return False
        except Exception:
            return False
        self._pending_target = widget
        self._schedule()
        return True

    def _reveal_now(self, widget):
        width, height = self._extent
        left = widget.winfo_rootx() - self.content.winfo_rootx()
        top = widget.winfo_rooty() - self.content.winfo_rooty()
        x = visible_start(left, widget.winfo_width(), self.canvas.canvasx(0),
                          self.canvas.winfo_width(), width)
        y = visible_start(top, widget.winfo_height(), self.canvas.canvasy(0),
                          self.canvas.winfo_height(), height)
        self.canvas.xview_moveto(x / width)
        self.canvas.yview_moveto(y / height)

    def _destroyed(self, event):
        if event.widget is self.frame:
            self.dispose()

    def dispose(self):
        if self._closed:
            return
        self._closed = True
        if self._idle_id is not None:
            try:
                self.frame.after_cancel(self._idle_id)
            except Exception:
                pass
            self._idle_id = None
        self._pending_target = None
        for widget, sequence, identifier in self._bindings:
            if identifier:
                try:
                    widget.unbind(sequence, identifier)
                except Exception:
                    pass
        self._bindings.clear()
        self._watched.clear()

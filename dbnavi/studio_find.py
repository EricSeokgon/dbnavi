"""Local, literal search of the active SQL buffer. No Tk imports at module load."""
from __future__ import annotations

from .core import MAX_SQL_BYTES, NaviError
from .studio_editor import _check
from .studio_layout import FlowRow


MAX_FIND_CHARS = 256


def find_spans(sql, term, *, match_case=False):
    """Return non-overlapping Python character ranges in the *original* text."""
    _check(sql)
    if not isinstance(term, str) or len(term) > MAX_FIND_CHARS or any(ch in term for ch in '\n\r\0'):
        raise ValueError(f'Enter one line of up to {MAX_FIND_CHARS} characters.')
    if not term:
        return ()

    text, needle = (sql, term) if match_case else (sql.casefold(), term.casefold())
    # A folded character can expand (e.g. ß -> ss). Never highlight half of
    # one character, or use a folded offset to index the original editor.
    boundaries = None
    if len(text) != len(sql):
        boundaries = {0: 0}
        offset = 0
        for index, char in enumerate(sql, 1):
            offset += len(char.casefold())
            boundaries[offset] = index

    spans = []
    start = 0
    while (start := text.find(needle, start)) >= 0:
        end = start + len(needle)
        if boundaries is None:
            spans.append((start, end))
        elif start in boundaries and end in boundaries:
            spans.append((boundaries[start], boundaries[end]))
        else:
            start += 1
            continue
        start = end
    return tuple(spans)


class SqlFindBar:
    """One transient bar for the shared Text widget. Clear it on editor load."""

    tag = 'sql_find_hit'

    def __init__(self, app, tools, files):
        self.app = app
        tk, ttk = app.tk, app.ttk
        self.visible = False
        self.spans = ()
        self.position = 0
        self.term = tk.StringVar(master=app.root)
        self.match_case = tk.BooleanVar(master=app.root)
        self.status = tk.StringVar(master=app.root)
        self.button = ttk.Button(files, text='Find SQL (Ctrl+F)', command=self.show)
        self.frame = ttk.Frame(tools)
        self.frame.columnconfigure(0, weight=1)
        row = ttk.Frame(self.frame)
        row.grid(row=0, column=0, sticky='ew')
        field = ttk.Frame(row)
        ttk.Label(field, text='Find in SQL').pack(side='left', padx=(0, 5))
        self.entry = ttk.Entry(field, width=22, textvariable=self.term, exportselection=False)
        self.entry.pack(side='left')
        self.case_button = ttk.Checkbutton(row, text='Match case', variable=self.match_case)
        self.previous_button = ttk.Button(row, text='Previous', command=lambda: self.move(-1))
        self.next_button = ttk.Button(row, text='Next', command=lambda: self.move(1))
        self.close_button = ttk.Button(row, text='Close find', command=self.hide)
        FlowRow(row, (field, self.case_button, self.previous_button, self.next_button,
                      self.close_button), gap=5)
        ttk.Label(self.frame, textvariable=self.status).grid(row=1, column=0, sticky='w')
        app.sql.tag_configure(self.tag, background='#ffe08a', foreground='#182d40')
        for widget in (app.sql, self.button, self.entry, self.case_button,
                       self.previous_button, self.next_button, self.close_button):
            widget.bind('<Control-f>', self.show)
            widget.bind('<F3>', lambda _event: self.move(1))
            widget.bind('<Shift-F3>', lambda _event: self.move(-1))
            widget.bind('<Escape>', self.hide)
        self.entry.bind('<Return>', lambda _event: self.move(1))
        self.entry.bind('<Shift-Return>', lambda _event: self.move(-1))
        self.term.trace_add('write', self._changed)
        self.match_case.trace_add('write', self._changed)

    def controls(self):
        disabled = self.app.busy or self.app.closed
        for w in (self.button, self.entry, self.case_button, self.close_button):
            w.configure(state='disabled' if disabled else 'normal')
        for w in (self.previous_button, self.next_button):
            w.configure(state='disabled' if disabled or not self.spans else 'normal')

    def show(self, event=None):
        if self.app.closed or self.app.busy:
            return 'break'
        sql = self.app.sql
        if not self.visible:
            self.frame.grid(row=4, column=0, columnspan=3, sticky='ew', pady=(5, 0))
            self.visible = True
            self.refresh()
        if (event is None or event.widget is sql) and sql.tag_ranges('sel'):
            selection = sql.get('sel.first', 'sel.last')
            if len(selection) <= MAX_FIND_CHARS and not any(c in selection for c in '\r\n\0'):
                self.term.set(selection)
        self.entry.focus_set()
        self.entry.selection_range(0, 'end')
        self.entry.icursor('end')
        return 'break'

    def reset(self):
        if not self.visible:
            return
        self.visible = False
        self.frame.grid_remove()
        self.app.sql.tag_remove(self.tag, '1.0', 'end')
        self.spans = ()
        self.position = 0
        self.term.set('')
        self.match_case.set(False)
        self.status.set('')

    def hide(self, _event=None):
        if self.visible and not self.app.closed and not self.app.busy:
            self.reset()
            self.app.sql.focus_set()
        return 'break'

    def _changed(self, *_args):
        self.refresh()

    def refresh(self, *, reveal=True):
        if not self.visible or self.app.closed or self.app.busy:
            return
        sql = self.app.sql
        self.spans = ()
        self.position = 0
        term = self.term.get()
        try:
            if term:
                self.spans = find_spans(sql.get('1.0', 'end-1c'), term,
                                        match_case=self.match_case.get())
        except ValueError as exc:
            self.status.set(str(exc))
        except NaviError:
            self.status.set(f'Find requires valid editor text up to {MAX_SQL_BYTES} UTF-8 bytes.')
        else:
            if self.spans:
                self._highlight(reveal)
            else:
                self.status.set('No matches' if term else 'Enter text to find. Esc returns to SQL.')
        if not self.spans:
            sql.tag_remove(self.tag, '1.0', 'end')
        self.controls()

    def move(self, direction):
        if not self.app.closed and not self.app.busy:
            if not self.visible:
                return self.show()
            if self.spans:
                self.position = (self.position + direction) % len(self.spans)
                self._highlight(True)
        return 'break'

    def _highlight(self, reveal):
        sql = self.app.sql
        start, end = self.spans[self.position]
        # Relative Text character movement respects Tcl's indexing even if
        # column numbers for supplementary characters differ across versions.
        first, last = f'1.0+{start}c', f'1.0+{end}c'
        sql.tag_remove(self.tag, '1.0', 'end')
        sql.tag_add(self.tag, first, last)
        if reveal:
            sql.see(first)
        prefix = sql.get('1.0', first)
        line = prefix.count('\n') + 1
        column = len(prefix) - prefix.rfind('\n')
        self.status.set(f'{self.position + 1} / {len(self.spans)}   ·   Line {line}, column {column}')

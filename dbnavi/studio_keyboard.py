"""Per-workspace keyboard navigation without source or model dispatch.

The shared SQL Text is outside the query notebook's tab frames, so query-tab
navigation deliberately uses StudioApp's existing editor switch operation.
"""
from __future__ import annotations


HELP_TITLE = 'Studio keyboard shortcuts'
KEYBOARD_HINT = 'F6: move focus | Ctrl+F6: next view | Ctrl+PageUp/Down: SQL tabs | F1: shortcuts'
KEYBOARD_HELP = (
    'Navigation\n'
    'F6 / Shift+F6: Next / previous focusable control, including leaving multiline text.\n'
    'Ctrl+F6 / Ctrl+Shift+F6: Next / previous workspace view.\n'
    'Ctrl+PageUp / Ctrl+PageDown: Previous / next query tab, from the SQL view only.\n'
    'F1: Show these keyboard shortcuts.\n\n'
    'SQL editor\n'
    'Tab: Insert a tab character. Existing Ctrl+Tab focus movement is unchanged.\n'
    'Ctrl+F: Find literal text in the active SQL editor. Esc: Close find.\n'
    'Ctrl+H: Replace the highlighted match or all matches in the active query.\n'
    'Ctrl+Z in SQL or Undo in Replace: Undo the last edit, including Replace all.\n'
    'F3 / Shift+F3: Next / previous match. Enter / Shift+Enter also work in Find.\n'
    'Ctrl+O: Open SQL text.\n'
    'Ctrl+S / Ctrl+Shift+S: Save SQL text / save SQL text as.\n'
    'Ctrl+Space: Choose a visible metadata completion.\n'
    'Ctrl+Enter: Explicitly run the current read query.\n\n'
    'Selecting a view or moving focus never runs a query or sends a model request. '
    'AI proposal generation and reviewed execution require their own explicit actions.'
)


class StudioKeyboard:
    """Bind only this workspace and its existing controls, never bind_all."""

    def __init__(self, app):
        self.app = app
        self.root = app.root
        navigation = (
            ('<F6>', lambda event: self._move_focus(event, reverse=False)),
            ('<Shift-F6>', lambda event: self._move_focus(event, reverse=True)),
            ('<Control-F6>', lambda event: self._cycle_view(event, 1)),
            ('<Control-Shift-F6>', lambda event: self._cycle_view(event, -1)),
            ('<F1>', self._help_shortcut),
        )
        for sequence, callback in navigation:
            self.root.bind(sequence, callback, add='+')
        self.root.bind('<Control-Prior>', lambda event: self._cycle_query(event, -1), add='+')
        self.root.bind('<Control-Next>', lambda event: self._cycle_query(event, 1), add='+')

        pending = list(self.root.winfo_children())
        while pending:
            widget = pending.pop()
            if not self._owns(widget):
                continue
            pending.extend(widget.winfo_children())
            # Read-only review/output Text should be reachable for inspection.
            # Do not make the SQL editor focusable while it is later disabled.
            if (widget.winfo_class() == 'Text' and widget is not app.sql
                    and str(widget.cget('state')) == 'disabled'):
                widget.configure(takefocus=True)
            # Widget class bindings precede toplevel bindings. Handle these
            # gestures on each control before a class can consume or edit them.
            for sequence, callback in navigation:
                widget.bind(sequence, callback, add='+')
            if self._within_sql(widget):
                widget.bind('<Control-Prior>', lambda event: self._cycle_query(event, -1), add='+')
                widget.bind('<Control-Next>', lambda event: self._cycle_query(event, 1), add='+')

    def _owns(self, widget):
        try:
            return widget is not None and str(widget.winfo_toplevel()) == str(self.root)
        except Exception:
            # A focus target may already have been destroyed. Do not expose
            # Tcl errors or use another toplevel's keyboard event.
            return False

    def _event_widget(self, event):
        widget = getattr(event, 'widget', None)
        if widget is None:
            widget = self.root.focus_get()
        return widget if self._owns(widget) else None

    def _within_sql(self, widget):
        while widget is not None and widget is not self.root and widget is not self.app.query_tab:
            widget = widget.master
        return widget is self.app.query_tab

    def _move_focus(self, event, *, reverse):
        if self.app.closed:
            return 'break'
        widget = self._event_widget(event)
        if widget is not None:
            target = widget.tk_focusPrev() if reverse else widget.tk_focusNext()
            if self._owns(target):
                target.focus_set()
        return 'break'

    @staticmethod
    def _relative_tab(notebook, direction):
        tabs = tuple(tab for tab in notebook.tabs() if str(notebook.tab(tab, 'state')) == 'normal')
        selected = notebook.select()
        if selected not in tabs or len(tabs) < 2:
            return None
        return tabs[(tabs.index(selected) + direction) % len(tabs)]

    def _cycle_view(self, event, direction):
        if self.app.busy or self.app.closed or self._event_widget(event) is None:
            return 'break'
        target = self._relative_tab(self.app.tabs, direction)
        if target is not None:
            self.app.tabs.select(target)
            # The prior control may now be hidden. The notebook header is
            # visible and its normal Tab traversal enters the selected view.
            self.app.tabs.focus_set()
        return 'break'

    def _cycle_query(self, event, direction):
        if self.app.busy or self.app.closed:
            return 'break'
        widget = self._event_widget(event)
        if self.app.tabs.select() != str(self.app.query_tab):
            return 'break'
        if not self._within_sql(widget):
            return 'break'
        target = self._relative_tab(self.app.query_tabs, direction)
        if target is not None:
            self.app.query_tabs.select(target)
            # Use the same guarded transition as mouse selection. Its later
            # NotebookTabChanged event is harmless once this editor is active.
            self.app._switch_editor()
            self.app.sql.focus_set()
        return 'break'

    def _help_shortcut(self, event):
        if not self.app.closed and self._event_widget(event) is not None:
            self.show_help()
        return 'break'

    def show_help(self):
        if self.app.closed:
            return False
        try:
            from tkinter import messagebox
            messagebox.showinfo(HELP_TITLE, KEYBOARD_HELP, parent=self.root)
        except Exception:
            return False
        return True

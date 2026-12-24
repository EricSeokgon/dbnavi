"""Keyboard controller contracts with real editor state and headless widgets.

Actual Tk key dispatch and frozen runtime coverage live in the runtime check.
"""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi.studio import StudioApp
from dbnavi.studio_editor import EditorTabs
from dbnavi.studio_keyboard import HELP_TITLE, KEYBOARD_HELP, StudioKeyboard


class Variable:
    def __init__(self, value=''):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class Widget:
    def __init__(self, name, master=None, kind='TFrame', **options):
        self.name, self.master, self.kind = name, master, kind
        self.children, self.bindings, self.class_bindings = [], {}, {}
        self.options = {'state': 'normal', 'takefocus': ''}
        self.options.update(options)
        self.focus = None
        self.next_widget = self.previous_widget = None
        if master is not None:
            master.children.append(self)

    def __str__(self):
        return self.name

    def winfo_class(self):
        return self.kind

    def winfo_toplevel(self):
        return self if self.master is None or self.kind == 'Toplevel' else self.master.winfo_toplevel()

    def winfo_children(self):
        return tuple(self.children)

    def cget(self, name):
        return self.options[name]

    def configure(self, **options):
        self.options.update(options)

    def bind(self, sequence, callback, add=None):
        if add != '+':
            self.bindings[sequence] = []
        self.bindings.setdefault(sequence, []).append(callback)

    def bind_all(self, *_args, **_kwargs):
        raise AssertionError('Workspace shortcuts must not install global bindings')

    def focus_get(self):
        return self.winfo_toplevel().focus

    def focus_set(self):
        self.winfo_toplevel().focus = self

    def tk_focusNext(self):
        return self.next_widget

    def tk_focusPrev(self):
        return self.previous_widget

    def send(self, sequence):
        """Exercise instance/class/toplevel ordering, not native keyboard input."""
        event = SimpleNamespace(widget=self)
        for callback in self.bindings.get(sequence, ()):
            if callback(event) == 'break':
                return 'break'
        if sequence in self.class_bindings:
            if self.class_bindings[sequence](event) == 'break':
                return 'break'
        top = self.winfo_toplevel()
        if top is not self:
            for callback in top.bindings.get(sequence, ()):
                if callback(event) == 'break':
                    return 'break'
        return None


class Text(Widget):
    def __init__(self, name, master, **options):
        super().__init__(name, master, 'Text', **options)
        self.value = ''
        self.modified = False
        self.edit_reset = Mock()

    def get(self, *_args):
        return self.value

    def delete(self, *_args):
        self.value = ''

    def insert(self, _index, value):
        self.value += value

    def edit_modified(self, value=None):
        if value is None:
            return self.modified
        self.modified = value


class Notebook(Widget):
    def __init__(self, name, master):
        super().__init__(name, master, 'TNotebook')
        self.pages, self.states, self.labels = [], {}, {}
        self.selected = ''

    def add(self, frame):
        key = str(frame)
        self.pages.append(key)
        self.states[key] = 'normal'
        if not self.selected:
            self.selected = key

    def tabs(self):
        return tuple(self.pages)

    def select(self, frame=None):
        if frame is None:
            return self.selected
        self.selected = str(frame)

    def tab(self, frame, option=None, **options):
        key = str(frame)
        if option == 'state':
            return self.states[key]
        if 'text' in options:
            self.labels[key] = options['text']


class StudioKeyboardTests(unittest.TestCase):
    def setUp(self):
        app = StudioApp.__new__(StudioApp)
        app.sql_find = Mock()
        app.root = Widget('.workspace', kind='Toplevel')
        app.closed = app.busy = app.loading_editor = False
        app.tabs = Notebook('.workspace.views', app.root)
        views = [Widget('.workspace.views.' + name, app.tabs)
                 for name in ('details', 'sql', 'erd', 'ai', 'performance', 'history')]
        for view in views:
            app.tabs.add(view)
        app.query_tab = views[1]
        app.query_tabs = Notebook('.workspace.views.sql.tabs', app.query_tab)
        app.editor_tabs = EditorTabs()
        app.editor_tabs.add()
        app.editor_tabs.add()
        app.editor_frames = {}
        for index, state in enumerate(app.editor_tabs.tabs):
            frame = Widget('.workspace.views.sql.tabs.tab' + str(index), app.query_tabs)
            app.editor_frames[state] = frame
            app.query_tabs.add(frame)
            state.sql = state.saved_sql = 'SELECT ' + str(index + 1)
            state.parameters = '[' + str(index + 1) + ']'
            state.rows = str(index + 10)
            state.timeout = str(index + 1500)
            state.grid = object()
            state.result_status = 'result ' + str(index)
            state.search = 'search ' + str(index)
            state.sort_column = index
            state.descending = index == 1
        app.active_editor = app.editor_tabs.tabs[0]
        editor = Widget('.workspace.views.sql.editor', app.query_tab)
        app.sql = Text('.workspace.views.sql.editor.text', editor)
        app.params_entry = Widget('.workspace.views.sql.params', app.query_tab, 'TEntry')
        app.review = Text('.workspace.views.ai.review', views[3], state='disabled')
        app.question = Text('.workspace.views.ai.question', views[3])
        app.search_entry = Widget('.workspace.search', app.root, 'TEntry')
        for name in ('parameters', 'max_rows', 'timeout', 'result_status', 'result_search',
                     'sql_file_status', 'status'):
            setattr(app, name, Variable())
        app._render_grid = Mock()
        app._highlight = Mock()
        app._controls = Mock()
        app._submit = Mock()
        app.client = SimpleNamespace(query=Mock(), refresh=Mock(), service=SimpleNamespace(call=Mock()))
        app.ai_panel = SimpleNamespace(generate=Mock(), run=Mock(), consent=Variable(True),
                                       proposal=object(), review_text='exact reviewed request')
        app._load_editor(app.active_editor)
        app.tabs.select(app.query_tab)
        app.sql.focus_set()
        self.app, self.views = app, views
        self.keyboard = StudioKeyboard(app)
        self.model_patch = patch('dbnavi.llm.LocalChatModel.complete')
        self.model = self.model_patch.start()
        self.addCleanup(self.model_patch.stop)
        self.addCleanup(self.assert_no_dispatch)

    def assert_no_dispatch(self):
        app = self.app
        app._submit.assert_not_called()
        app.client.query.assert_not_called()
        app.client.refresh.assert_not_called()
        app.client.service.call.assert_not_called()
        app.ai_panel.generate.assert_not_called()
        app.ai_panel.run.assert_not_called()
        self.model.assert_not_called()

    def state_snapshot(self, state):
        return (state.sql, state.saved_sql, state.file_snapshot, state.parameters, state.rows,
                state.timeout, state.grid, state.result_status, state.search,
                state.sort_column, state.descending)

    def test_focus_can_leave_multiline_text_and_return_without_changing_it(self):
        app = self.app
        app.sql.value = '-- pending SQL\nSELECT\tamount FROM orders'
        app.sql.next_widget = app.params_entry
        app.params_entry.previous_widget = app.sql
        before = app.sql.value
        self.assertEqual(app.sql.send('<F6>'), 'break')
        self.assertIs(app.root.focus_get(), app.params_entry)
        self.assertEqual(app.params_entry.send('<Shift-F6>'), 'break')
        self.assertIs(app.root.focus_get(), app.sql)
        self.assertEqual(app.sql.value, before)
        self.assertEqual(app.ai_panel.review_text, 'exact reviewed request')
        self.assertTrue(app.ai_panel.consent.get())

    def test_focus_only_remains_available_while_busy_but_closed_does_nothing(self):
        app = self.app
        app.sql.next_widget = app.params_entry
        app.busy = True
        app.sql.send('<F6>')
        self.assertIs(app.root.focus_get(), app.params_entry)
        app.closed = True
        app.params_entry.next_widget = app.sql
        app.params_entry.send('<F6>')
        self.assertIs(app.root.focus_get(), app.params_entry)

    def test_readonly_text_is_reachable_without_forcing_editable_text_focusability(self):
        app = self.app
        self.assertIs(app.review.cget('takefocus'), True)
        self.assertEqual(app.review.cget('state'), 'disabled')
        self.assertEqual(app.sql.cget('takefocus'), '')
        self.assertEqual(app.question.cget('takefocus'), '')
        app.review.previous_widget = app.question
        app.review.focus_set()
        app.review.send('<Shift-F6>')
        self.assertIs(app.root.focus_get(), app.question)
        self.assertEqual(app.review.cget('state'), 'disabled')

    def test_outer_view_shortcuts_wrap_and_focus_visible_notebook_without_editing(self):
        app = self.app
        app.sql.value = 'SELECT pending'
        proposal = app.ai_panel.proposal
        app.tabs.select(self.views[-1])
        app.review.focus_set()
        app.review.send('<Control-F6>')
        self.assertEqual(app.tabs.select(), str(self.views[0]))
        self.assertIs(app.root.focus_get(), app.tabs)
        app.tabs.send('<Control-Shift-F6>')
        self.assertEqual(app.tabs.select(), str(self.views[-1]))
        self.assertIs(app.root.focus_get(), app.tabs)
        self.assertEqual(app.sql.value, 'SELECT pending')
        self.assertIs(app.ai_panel.proposal, proposal)
        self.assertTrue(app.ai_panel.consent.get())

    def test_outer_view_navigation_skips_disabled_and_hidden_tabs(self):
        app = self.app
        app.tabs.select(self.views[0])
        app.tabs.states[str(self.views[1])] = 'disabled'
        app.tabs.states[str(self.views[2])] = 'hidden'
        app.search_entry.send('<Control-F6>')
        self.assertEqual(app.tabs.select(), str(self.views[3]))
        app.tabs.send('<Control-Shift-F6>')
        self.assertEqual(app.tabs.select(), str(self.views[0]))

    def test_query_navigation_uses_existing_switch_and_roundtrips_complete_editor_state(self):
        app = self.app
        first, second, third = app.editor_tabs.tabs
        second_before, third_before = self.state_snapshot(second), self.state_snapshot(third)
        grid = first.grid
        app.sql.value = '-- 수정한 SQL\nSELECT amount FROM orders'
        app.parameters.set('["pending bind"]')
        app.max_rows.set('27')
        app.timeout.set('1800')
        app.result_status.set('kept local result')
        app.result_search.set('pending filter')
        with patch.object(app, '_switch_editor', wraps=app._switch_editor) as switch:
            app.sql.send('<Control-Next>')
            self.assertIs(app.active_editor, second)
            self.assertIs(app.root.focus_get(), app.sql)
            self.assertEqual(app.sql.value, second.sql)
            app.params_entry.send('<Control-Prior>')
            self.assertIs(app.active_editor, first)
            self.assertEqual(switch.call_count, 2)
        self.assertEqual(app.sql.value, '-- 수정한 SQL\nSELECT amount FROM orders')
        self.assertEqual(app.parameters.get(), '["pending bind"]')
        self.assertEqual(app.max_rows.get(), '27')
        self.assertEqual(app.timeout.get(), '1800')
        self.assertEqual(app.result_status.get(), 'kept local result')
        self.assertEqual(app.result_search.get(), 'pending filter')
        self.assertIs(first.grid, grid)
        self.assertTrue(first.dirty)
        self.assertEqual(first.saved_sql, 'SELECT 1')
        self.assertEqual(self.state_snapshot(second), second_before)
        self.assertEqual(self.state_snapshot(third), third_before)

    def test_query_navigation_from_notebook_header_wraps_and_preempts_class_consumption(self):
        app = self.app
        app.query_tabs.class_bindings['<Control-Prior>'] = Mock(return_value='break')
        app.params_entry.class_bindings['<Control-Next>'] = Mock(return_value='break')
        app.query_tabs.send('<Control-Prior>')
        self.assertIs(app.active_editor, app.editor_tabs.tabs[-1])
        app.params_entry.send('<Control-Next>')
        self.assertIs(app.active_editor, app.editor_tabs.tabs[0])
        app.query_tabs.class_bindings['<Control-Prior>'].assert_not_called()
        app.params_entry.class_bindings['<Control-Next>'].assert_not_called()

    def test_query_shortcuts_require_sql_view_and_sql_descendant(self):
        app = self.app
        first = app.active_editor
        app.search_entry.send('<Control-Next>')
        self.assertIs(app.active_editor, first)
        app.tabs.select(self.views[3])
        app.sql.send('<Control-Next>')  # A stale hidden SQL focus does not switch.
        app.question.send('<Control-Prior>')
        self.assertIs(app.active_editor, first)
        self.assertEqual(app.query_tabs.select(), str(app.editor_frames[first]))

    def test_busy_and_closed_block_view_and_query_transitions_before_state_save(self):
        app = self.app
        for blocked in ('busy', 'closed'):
            with self.subTest(blocked=blocked):
                setattr(app, blocked, True)
                before = (app.tabs.select(), app.query_tabs.select(), app.active_editor,
                          tuple(self.state_snapshot(state) for state in app.editor_tabs.tabs))
                app.sql.value = 'not saved by a blocked shortcut'
                with patch.object(app, '_switch_editor', wraps=app._switch_editor) as switch:
                    for widget, gesture in ((app.sql, '<Control-F6>'),
                                            (app.tabs, '<Control-Shift-F6>'),
                                            (app.params_entry, '<Control-Next>'),
                                            (app.query_tabs, '<Control-Prior>')):
                        self.assertEqual(widget.send(gesture), 'break')
                    switch.assert_not_called()
                self.assertEqual((app.tabs.select(), app.query_tabs.select(), app.active_editor,
                                  tuple(self.state_snapshot(state) for state in app.editor_tabs.tabs)), before)
                setattr(app, blocked, False)

    def test_one_query_tab_has_no_transition_or_editor_reset(self):
        app = self.app
        app.query_tabs.pages = [str(app.editor_frames[app.active_editor])]
        app.sql.value = 'pending single-tab edit'
        with patch.object(app, '_switch_editor', wraps=app._switch_editor) as switch:
            app.sql.send('<Control-Next>')
            app.sql.send('<Control-Prior>')
            switch.assert_not_called()
        self.assertEqual(app.sql.value, 'pending single-tab edit')

    def test_other_toplevels_and_focus_targets_are_isolated(self):
        app = self.app
        popup = Widget('.workspace.popup', app.root, 'Toplevel')
        popup_text = Text('.workspace.popup.text', popup, state='disabled')
        helper = StudioKeyboard(app)
        before = app.tabs.select()
        event = SimpleNamespace(widget=popup_text)
        self.assertEqual(helper._cycle_view(event, 1), 'break')
        self.assertEqual(helper._cycle_query(event, 1), 'break')
        app.sql.next_widget = popup_text
        app.sql.focus_set()
        app.sql.send('<F6>')
        self.assertIs(app.root.focus_get(), app.sql)
        self.assertEqual(app.tabs.select(), before)
        self.assertEqual(popup_text.bindings, {})
        self.assertEqual(popup_text.cget('takefocus'), '')

    def test_help_is_fixed_parented_and_preserves_review_authority(self):
        app = self.app
        proposal = app.ai_panel.proposal
        before = self.state_snapshot(app.active_editor)
        with patch('tkinter.messagebox.showinfo') as message:
            app.sql.send('<F1>')
            message.assert_called_once_with(HELP_TITLE, KEYBOARD_HELP, parent=app.root)
        self.assertIs(app.ai_panel.proposal, proposal)
        self.assertTrue(app.ai_panel.consent.get())
        self.assertEqual(self.state_snapshot(app.active_editor), before)
        self.assertIn('Ctrl+Enter: Explicitly run', KEYBOARD_HELP)
        self.assertIn('Ctrl+H', KEYBOARD_HELP)
        self.assertIn('Ctrl+Z', KEYBOARD_HELP)

    def test_closed_help_and_dialog_failure_do_not_dispatch_or_expose_exception_text(self):
        app = self.app
        with patch('tkinter.messagebox.showinfo', side_effect=RuntimeError('private local detail')) as message:
            self.assertFalse(self.keyboard.show_help())
            app.closed = True
            self.assertFalse(self.keyboard.show_help())
            app.sql.send('<F1>')
            self.assertEqual(message.call_count, 1)
        self.assertNotIn('private local detail', app.status.get())
        self.assertNotIn('private local detail', KEYBOARD_HELP)


if __name__ == '__main__':
    unittest.main()

"""SQL text search is separate from execution, returned cells and SQL files."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from dbnavi.core import MAX_SQL_BYTES, NaviError
from dbnavi.studio_find import find_spans, MAX_FIND_CHARS, SqlFindBar


class LiteralFindTests(unittest.TestCase):
    def test_search_includes_literals_and_comments_without_regex_or_sql_semantics(self):
        text = "SELECT 'a.b', axb -- A.B"
        self.assertEqual(find_spans(text, 'a.b'), ((8, 11), (21, 24)))
        self.assertEqual(find_spans(text, 'a.b', match_case=True), ((8, 11),))
        self.assertFalse(find_spans(text, '.*'))
        self.assertEqual(find_spans('a?a?', '?'), ((1, 2), (3, 4)))

    def test_whitespace_empty_and_non_overlapping(self):
        self.assertEqual(find_spans('a  b', ' '), ((1, 2), (2, 3)))
        self.assertEqual(find_spans('aaaaa', 'aa'), ((0, 2), (2, 4)))
        self.assertEqual(find_spans('', 'x'), ())
        self.assertEqual(find_spans('anything', ''), ())

    def test_casefold_preserves_source_boundaries(self):
        text = 'İ ß 한글 😀\nStraße STRASSE'
        spans = find_spans(text, 'strasse')
        self.assertEqual([text[a:b] for a, b in spans], ['Straße', 'STRASSE'])
        self.assertEqual(find_spans('ßs', 's'), ((1, 2),))
        self.assertEqual(find_spans('sß', 'ss'), ((1, 2),))
        self.assertEqual(find_spans('ß', 'ss', match_case=True), ())
        self.assertEqual(find_spans('한글 😀 한글', '한글'), ((0, 2), (5, 7)))

    def test_limits_count_characters_in_term_and_utf8_bytes_in_sql(self):
        term = '한' * MAX_FIND_CHARS
        self.assertEqual(find_spans(term, term), ((0, MAX_FIND_CHARS),))
        for invalid in (term + '글', 'a\nb', 'a\rb', 'a\0b'):
            with self.subTest(invalid=len(invalid)), self.assertRaises(ValueError):
                find_spans('SELECT', invalid)
        self.assertEqual(len(find_spans('x' * MAX_SQL_BYTES, 'x')), MAX_SQL_BYTES)
        for text in ('\0', '한' * (MAX_SQL_BYTES // 3 + 1)):
            with self.assertRaises(NaviError):
                find_spans(text, 'x')


class _BarFixture(unittest.TestCase):
    """Use Tcl variables for real write traces and stub only the widgets."""

    def setUp(self):
        try:
            import tkinter as tk
        except ImportError:
            self.skipTest('Tkinter is unavailable')
        try:
            root = tk.Tcl()
        except tk.TclError:
            self.skipTest('A Tcl interpreter is unavailable')
        sql = Mock(spec=tk.Text)
        sql.tag_ranges.return_value = ()
        self.text = "SELECT amount\nFROM 주문 WHERE AMOUNT > ?"
        self.selection = ''
        self.selection_start = 7

        def read(first, last):
            if first == 'sel.first':
                return self.selection
            self.assertEqual(first, '1.0')
            if last == 'sel.first':
                return self.text[:self.selection_start]
            if last == 'end-1c':
                return self.text
            return self.text[:int(last[4:-1])]

        sql.get.side_effect = read
        ttk = Mock()
        for name in ('Entry', 'Checkbutton', 'Frame', 'Button', 'Label'):
            getattr(ttk, name).side_effect = lambda *args, **kwargs: Mock()
        self.app = SimpleNamespace(root=root, tk=tk, ttk=ttk, busy=False, closed=False, sql=sql)
        with patch('dbnavi.studio_find.FlowRow'):
            self.find = SqlFindBar(self.app, Mock(), Mock())
        self.sql = sql


class FindBarTests(_BarFixture):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.check_read_only)

    def check_read_only(self):
        for name in ('insert', 'delete', 'replace', 'mark_set', 'edit_reset', 'edit_modified',
                     'clipboard_append', 'clipboard_clear'):
            getattr(self.sql, name).assert_not_called()
        for op in (self.sql.tag_add, self.sql.tag_remove):
            for call in op.call_args_list:
                self.assertEqual(call.args[0], self.find.tag)

    def test_auto_find_position_count_case_and_both_wraps(self):
        bar = self.find
        self.assertEqual(bar.show(), 'break')
        bar.term.set('amount')
        self.assertIn('1 / 2', bar.status.get())
        self.assertIn('Line 1, column 8', bar.status.get())
        self.sql.tag_add.assert_called_with(bar.tag, '1.0+7c', '1.0+13c')
        self.assertEqual(bar.move(-1), 'break')
        self.assertIn('2 / 2', bar.status.get())
        self.assertIn('Line 2, column 15', bar.status.get())
        bar.move(1)
        self.assertEqual(bar.position, 0)
        bar.match_case.set(True)
        self.assertEqual(len(bar.spans), 1)
        bar.term.set('AmOuNt')
        self.assertEqual(bar.status.get(), 'No matches')
        bar.next_button.configure.assert_called_with(state='disabled')
        bar.previous_button.configure.assert_called_with(state='disabled')

    def test_selected_word_is_local_and_close_clears_state(self):
        bar = self.find
        self.sql.tag_ranges.return_value = ('1.7', '1.13')
        self.selection = 'amount'
        bar.show()
        self.assertEqual(bar.term.get(), self.selection)
        bar.match_case.set(True)
        bar.move(1)
        self.assertEqual(bar.hide(), 'break')
        self.sql.focus_set.assert_called_once_with()
        self.assertFalse(bar.visible or bar.match_case.get() or bar.term.get() or bar.spans)
        self.assertEqual(bar.status.get(), '')
        bar.frame.grid_remove.assert_called_once_with()
        bar.hide()
        self.sql.focus_set.assert_called_once_with()

    def test_oversized_and_multiline_selection_not_copied_to_field(self):
        self.sql.tag_ranges.return_value = ('1.0', '2.2')
        for self.selection in ('x' * (MAX_FIND_CHARS + 1), 'a\nb'):
            self.find.show()
            self.assertEqual(self.find.term.get(), '')
            self.find.reset()

    def test_editor_change_drops_stale_hits_without_scrolling_away(self):
        bar = self.find
        bar.show()
        bar.term.set('amount')
        bar.move(1)
        self.sql.see.reset_mock()
        self.text = 'SELECT 1'
        bar.refresh(reveal=False)
        self.assertEqual(bar.status.get(), 'No matches')
        self.assertEqual(bar.spans, ())
        self.text = 'SELECT amount'
        bar.refresh(reveal=False)
        self.assertEqual(bar.position, 0)
        self.assertEqual(len(bar.spans), 1)
        self.sql.see.assert_not_called()

    def test_invalid_input_clears_previous_hit_and_never_echoes_text(self):
        bar = self.find
        bar.show()
        bar.term.set('amount')
        bar.term.set('private\ntext')
        self.assertFalse(bar.spans)
        self.assertNotIn('private', bar.status.get())
        self.assertIn('256', bar.status.get())
        self.text = 'private' * MAX_SQL_BYTES
        bar.term.set('private')
        self.assertFalse(bar.spans)
        self.assertNotIn('private', bar.status.get())
        self.assertIn('UTF-8', bar.status.get())

    def test_busy_or_closed_cannot_open_or_navigate(self):
        bar = self.find
        bar.show()
        bar.term.set('amount')
        for flag in ('busy', 'closed'):
            setattr(self.app, flag, True)
            bar.controls()
            bar.button.configure.assert_called_with(state='disabled')
            bar.entry.configure.assert_called_with(state='disabled')
            self.assertEqual(bar.move(-1), 'break')
            self.assertEqual(bar.position, 0)
            bar.reset()
            self.assertEqual(bar.show(), 'break')
            self.assertFalse(bar.visible)
            setattr(self.app, flag, False)
            bar.show()
            bar.term.set('amount')

    def test_hidden_bar_skips_reads_and_f3_opens_it(self):
        bar = self.find
        bar.refresh()
        self.sql.get.assert_not_called()
        self.assertEqual(bar.move(1), 'break')
        self.assertTrue(bar.visible)
        bar.entry.focus_set.assert_called_once_with()


class ReplaceBarTests(_BarFixture):
    def setUp(self):
        super().setUp()
        self.bar = self.find
        self.app._editor_modified = Mock(side_effect=lambda: self.bar.refresh(reveal=False))

        def edit(first, last, value):
            start, end = int(first[4:-1]), int(last[4:-1])
            self.text = self.text[:start] + value + self.text[end:]

        self.sql.replace.side_effect = edit

    def prepare(self, term, replacement):
        self.bar.show_replace(SimpleNamespace(widget=self.sql))
        self.bar.term.set(term)
        self.bar.replacement.set(replacement)

    def test_ctrl_h_uses_actual_selected_occurrence_then_advances(self):
        self.selection = 'AMOUNT'
        self.selection_start = self.text.index(self.selection)
        self.sql.tag_ranges.return_value = ('2.14', '2.20')
        self.assertEqual(self.bar.show_replace(SimpleNamespace(widget=self.sql)), 'break')
        self.assertEqual(self.bar.position, 1)
        self.bar.replace_entry.focus_set.assert_called_once_with()
        self.bar.replacement.set('금액')
        self.bar.replace()
        self.assertEqual(self.text, 'SELECT amount\nFROM 주문 WHERE 금액 > ?')
        self.assertIn('1 / 1', self.bar.status.get())
        self.assertEqual(self.bar.position, 0)
        self.app._editor_modified.assert_called_once_with()

    def test_toggle_keeps_navigation_and_skips_inserted_matches(self):
        self.text = 'id id id'
        self.selection = 'id'
        self.selection_start = 0
        self.sql.tag_ranges.return_value = ('1.0', '1.2')
        self.bar.show()
        self.bar.move(1)
        self.bar.show_replace()
        self.bar.replacement.set('id_id')
        self.bar.replace()
        self.assertEqual(self.text, 'id id_id id')
        self.assertEqual(self.bar.spans[self.bar.position], (9, 11))
        self.bar.replacement.set('')
        self.bar.replace()
        self.assertEqual(self.text, 'id id_id ')
        self.assertEqual(self.bar.position, 0)

    def test_overlapping_or_invalid_selection_never_targets_an_earlier_hit(self):
        self.text = 'banana\nanother'
        self.sql.tag_ranges.return_value = ('1.3', '1.6')
        self.selection_start = 3
        for self.selection in ('ana', 'ana\na', 'x' * (MAX_FIND_CHARS + 1)):
            self.bar.show()
            self.bar.term.set('banana')
            self.bar.show_replace(SimpleNamespace(widget=self.sql))
            self.assertFalse(self.bar.spans or self.bar.term.get())
            self.bar.replace()
            self.bar.replace(all_hits=True)
            self.sql.replace.assert_not_called()

    def test_replace_all_single_native_edit_literal_and_nonrecursive(self):
        self.text = "SELECT 'a.b', axb -- A.B\nFROM t"
        self.prepare('a.b', r'a.b\1$')
        self.sql.reset_mock()
        self.bar.replace(all_hits=True)
        self.assertEqual(self.text, "SELECT 'a.b\\1$', axb -- a.b\\1$\nFROM t")
        self.assertEqual([c for c in self.sql.method_calls if c[0] in ('edit_separator', 'replace')],
                         [call.edit_separator(), call.replace('1.0+8c', '1.0+24c',
                          "a.b\\1$', axb -- a.b\\1$"), call.edit_separator()])
        self.assertIn('Replaced 2', self.bar.status.get())
        self.bar.undo()
        self.sql.event_generate.assert_called_once_with('<<Undo>>')
        self.sql.edit_reset.assert_not_called()

    def test_unicode_whole_matches_and_explicit_case(self):
        self.text = '😀 Straße STRASSE strasse 한글'
        self.prepare('STRASSE', '도로')
        self.bar.match_case.set(True)
        self.bar.replace(all_hits=True)
        self.assertEqual(self.text, '😀 Straße 도로 strasse 한글')
        self.bar.match_case.set(False)
        self.bar.replace(all_hits=True)
        self.assertEqual(self.text, '😀 도로 도로 도로 한글')
        self.assertFalse(self.bar.spans)
        self.bar.replace_button.configure.assert_called_with(state='disabled')

    def test_delete_adjacent_nonoverlapping_hits_and_whole_buffer(self):
        self.text = 'aaaaa'
        self.prepare('aa', '')
        self.bar.replace(all_hits=True)
        self.assertEqual(self.text, 'a')
        self.bar.term.set('a')
        self.bar.replace()
        self.assertEqual(self.text, '')
        self.assertFalse(self.bar.spans)

    def test_invalid_value_and_no_op_leave_undo_history_alone(self):
        self.text = 'id id'
        self.prepare('id', 'id')
        self.bar.replace()
        self.assertEqual(self.bar.position, 1)
        for value in ('private\nline', 'private\rline', 'private\0line', 'x' * (MAX_FIND_CHARS + 1)):
            with self.subTest(value=len(value)):
                self.bar.replacement.set(value)
                self.bar.replace(all_hits=True)
                self.assertIn('256', self.bar.status.get())
                self.assertNotIn('private', self.bar.status.get())
        self.bar.replacement.set('new')
        for term in ('', 'missing', '\na'):
            self.bar.term.set(term)
            self.bar.replace(all_hits=True)
        self.assertEqual(self.text, 'id id')
        self.sql.replace.assert_not_called()
        self.sql.edit_separator.assert_not_called()
        self.app._editor_modified.assert_not_called()

    def test_utf8_limit_counts_unchanged_text_and_rejects_entire_batch(self):
        self.text = 'x' * (MAX_SQL_BYTES - 6) + 'aa'
        self.prepare('a', '한글')
        self.bar.replace(all_hits=True)
        self.assertIn('UTF-8', self.bar.status.get())
        self.sql.replace.assert_not_called()
        self.sql.edit_separator.assert_not_called()
        self.bar.replacement.set('한')
        self.bar.replace(all_hits=True)
        self.assertEqual(self.text, 'x' * (MAX_SQL_BYTES - 6) + '한한')
        self.assertEqual(len(self.text.encode()), MAX_SQL_BYTES)

    def test_pending_editor_change_cannot_apply_stale_offsets(self):
        self.prepare('amount', 'sum')
        self.text = 'SELECT 1, amount'
        self.bar.replace()
        self.sql.replace.assert_not_called()
        self.assertEqual(self.bar.spans, ((10, 16),))
        self.assertIn('SQL changed', self.bar.status.get())

    def test_guards_and_reset_clear_both_fields(self):
        self.prepare('amount', 'secret')
        for flag in ('busy', 'closed'):
            setattr(self.app, flag, True)
            self.bar.controls()
            for control in (self.bar.replace_button, self.bar.replace_all_button,
                            self.bar.replace_entry, self.bar.undo_button):
                control.configure.assert_called_with(state='disabled')
            self.bar.replace()
            self.bar.replace(all_hits=True)
            self.bar.undo()
            setattr(self.app, flag, False)
        self.bar.reset()
        self.assertFalse(self.bar.replacing or self.bar.term.get() or self.bar.replacement.get())
        self.bar.show()
        self.bar.term.set('amount')
        self.bar.replace()
        self.bar.undo()
        self.sql.replace.assert_not_called()
        self.sql.event_generate.assert_not_called()

"""Local viewport bounds and widget lifecycle without a desktop display."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from dbnavi.studio_scroll import ScrollArea, visible_start


class Widget:
    serial = 0

    def __init__(self, master=None, *, kind='Frame', **options):
        Widget.serial += 1
        self.name = 'widget' + str(Widget.serial)
        self.master, self.kind = master, kind
        self.options = dict(options)
        self.children, self.bindings = [], {}
        self.width, self.height = 200, 100
        self.requested_height = 100
        self.left = self.top = 0
        self.exists = self.visible = True
        self.grid_options = None
        self.invoked = Mock(side_effect=AssertionError('Layout must not invoke a control'))
        if master is not None:
            master.children.append(self)
            self.scheduler = master.scheduler
        else:
            self.scheduler = self
            self.pending, self.cancelled = {}, []
            self.next_id = 0
            self.focused = None

    def __str__(self):
        return self.name

    def columnconfigure(self, *_args, **_kwargs):
        pass

    rowconfigure = columnconfigure

    def grid(self, **options):
        self.grid_options = options

    def configure(self, **options):
        self.options.update(options)

    def bind(self, sequence, callback, add=None):
        assert add == '+'
        identifier = 'binding' + str(sum(len(v) for v in self.bindings.values()) + 1)
        self.bindings.setdefault(sequence, []).append((identifier, callback))
        return identifier

    def unbind(self, sequence, identifier):
        self.bindings[sequence] = [(key, value) for key, value in self.bindings[sequence]
                                   if key != identifier]

    def emit(self, sequence):
        event = SimpleNamespace(widget=self, width=self.width, height=self.height)
        for _identifier, callback in list(self.bindings.get(sequence, ())):
            callback(event)

    def after_idle(self, callback):
        root = self.scheduler
        root.next_id += 1
        identifier = 'idle' + str(root.next_id)
        root.pending[identifier] = callback
        return identifier

    def after_cancel(self, identifier):
        self.scheduler.cancelled.append(identifier)
        self.scheduler.pending.pop(identifier, None)

    def flush(self):
        for _ in range(30):
            if not self.pending:
                return
            work, self.pending = self.pending, {}
            for callback in work.values():
                callback()
        raise AssertionError('Layout callbacks did not settle')

    def winfo_exists(self):
        return self.exists

    def winfo_viewable(self):
        return self.visible

    def winfo_toplevel(self):
        current = self
        while current.master is not None and current.kind != 'Toplevel':
            current = current.master
        return current

    def winfo_children(self):
        return list(self.children)

    def winfo_width(self):
        return self.width

    def winfo_height(self):
        return self.height

    def winfo_reqheight(self):
        return self.requested_height

    def winfo_rootx(self):
        if self.master is None:
            return self.left
        offset = -self.master.x if isinstance(self.master, Canvas) else self.left
        return self.master.winfo_rootx() + offset

    def winfo_rooty(self):
        if self.master is None:
            return self.top
        offset = -self.master.y if isinstance(self.master, Canvas) else self.top
        return self.master.winfo_rooty() + offset

    def focus_get(self):
        return self.scheduler.focused

    def set(self, *_args):
        pass


class Canvas(Widget):
    def __init__(self, master, **options):
        super().__init__(master, kind='Canvas', **options)
        self.x = self.y = 0
        self.window = None
        self.resize_count = 0

    def create_window(self, _x, _y, *, window, anchor):
        assert anchor == 'nw'
        self.window = window
        return 'content-window'

    def itemconfigure(self, identifier, *, width, height):
        assert identifier == 'content-window'
        self.resize_count += 1
        self.window.width, self.window.height = width, height
        self.window.emit('<Configure>')

    def canvasx(self, _position):
        return self.x

    def canvasy(self, _position):
        return self.y

    def xview_moveto(self, fraction):
        self.x = fraction * self.options['scrollregion'][2]

    def yview_moveto(self, fraction):
        self.y = fraction * self.options['scrollregion'][3]

    def xview(self, *_args):
        return ()

    def yview(self, *_args):
        return ()


class ScrollAreaTests(unittest.TestCase):
    def setUp(self):
        self.root = Widget()
        self.tk = SimpleNamespace(Canvas=Canvas)
        self.ttk = SimpleNamespace(Frame=Widget, Scrollbar=Widget)
        self.area = ScrollArea(self.root, self.tk, self.ttk, padding=12, min_width=400)
        self.area.content.requested_height = 700
        self.root.flush()

    def target(self, *, x=260, y=620, width=80, height=30, parent=None):
        widget = Widget(parent or self.area.content)
        widget.left, widget.top = x, y
        widget.width, widget.height = width, height
        return widget

    def assert_visible(self, widget):
        left = widget.winfo_rootx() - self.area.canvas.winfo_rootx()
        top = widget.winfo_rooty() - self.area.canvas.winfo_rooty()
        self.assertGreaterEqual(left, 0)
        self.assertGreaterEqual(top, 0)
        self.assertLessEqual(left + widget.width, self.area.canvas.width)
        self.assertLessEqual(top + widget.height, self.area.canvas.height)

    def test_content_covers_viewport_and_grows_to_form_height(self):
        self.assertEqual(self.area.canvas.options['scrollregion'], (0, 0, 400, 700))
        self.area.canvas.width, self.area.canvas.height = 800, 900
        self.area.canvas.emit('<Configure>')
        self.root.flush()
        self.assertEqual(self.area.canvas.options['scrollregion'], (0, 0, 800, 900))
        self.assertEqual((self.area.content.width, self.area.content.height), (800, 900))

    def test_reveal_scrolls_both_axes_and_preserves_control_state(self):
        widget = self.target()
        state = {'sql': 'SELECT ? -- 한글', 'binds': '[42]', 'consent': False}
        widget.options['draft'] = state
        before = dict(state)
        self.assertTrue(self.area.reveal(widget))
        self.root.flush()
        self.assert_visible(widget)
        self.assertAlmostEqual(self.area.canvas.x, 148)
        self.assertAlmostEqual(self.area.canvas.y, 558)
        self.assertEqual(state, before)
        widget.invoked.assert_not_called()

    def test_reveal_returns_to_top_left_without_negative_offsets(self):
        self.area.reveal(self.target())
        self.root.flush()
        first = self.target(x=2, y=3)
        self.area.reveal(first)
        self.root.flush()
        self.assertEqual((self.area.canvas.x, self.area.canvas.y), (0, 0))
        self.assert_visible(first)

    def test_already_visible_target_does_not_move_viewport(self):
        self.area.canvas.x, self.area.canvas.y = 50, 200
        self.area.reveal(self.target(x=70, y=220, width=80, height=30))
        self.root.flush()
        self.assertEqual((self.area.canvas.x, self.area.canvas.y), (50, 200))

    def test_oversized_targets_align_leading_edge_and_clamp(self):
        self.assertEqual(visible_start(120, 300, 0, 100, 600), 112)
        self.assertEqual(visible_start(590, 80, 0, 100, 600), 500)
        self.assertEqual(visible_start(0, 80, 500, 100, 600), 0)
        self.assertEqual(visible_start(10, 20, 0, 100, 60), 0)

    def test_foreign_hidden_and_destroyed_targets_are_ignored(self):
        outside = Widget(self.root)
        popup = Widget(self.area.content, kind='Toplevel')
        foreign = Widget(popup)
        hidden, destroyed = self.target(), self.target()
        hidden.visible = False
        destroyed.exists = False
        for target in (None, outside, foreign, hidden, destroyed):
            with self.subTest(target=str(target)):
                self.assertFalse(self.area.reveal(target))
        self.assertFalse(self.root.pending)

    def test_target_destroyed_after_focus_does_not_scroll_or_error(self):
        target = self.target()
        self.assertTrue(self.area.reveal(target))
        target.exists = False
        self.root.flush()
        self.assertEqual((self.area.canvas.x, self.area.canvas.y), (0, 0))
        self.assertIsNone(self.area._pending_target)

    def test_focus_bindings_are_local_idempotent_and_cover_new_children(self):
        target = self.target()
        popup = Widget(self.area.content, kind='Toplevel')
        foreign = Widget(popup)
        self.area.bind_focus()
        self.area.bind_focus()
        self.assertEqual(len(target.bindings['<FocusIn>']), 1)
        self.assertEqual(set(target.bindings), {'<FocusIn>', '<Configure>'})
        self.assertFalse(popup.bindings)
        self.assertFalse(foreign.bindings)
        added = self.target(x=5, y=5)
        self.area.bind_focus()
        self.assertEqual(len(added.bindings['<FocusIn>']), 1)
        target.emit('<FocusIn>')
        self.root.flush()
        self.assert_visible(target)

    def test_resize_preserves_visibility_of_focused_child(self):
        target = self.target()
        self.root.focused = target
        self.area.canvas.width, self.area.canvas.height = 180, 80
        self.area.canvas.emit('<Configure>')
        self.root.flush()
        self.assert_visible(target)
        target.invoked.assert_not_called()

    def test_manual_scroll_position_is_not_undone_by_position_only_events(self):
        self.area.canvas.yview_moveto(0.4)
        before = self.area.canvas.y
        self.area.content.emit('<Configure>')
        self.root.flush()
        self.assertEqual(self.area.canvas.y, before)
        self.assertFalse(self.root.pending)

    def test_resize_requests_coalesce_and_stop_when_geometry_is_stable(self):
        original = self.area.canvas.resize_count
        for _ in range(10):
            self.area._schedule()
        self.assertEqual(len(self.root.pending), 1)
        self.root.flush()
        self.assertEqual(self.area.canvas.resize_count, original)
        self.assertFalse(self.root.pending)
        child = self.target()
        self.area.bind_focus()
        self.area.content.requested_height = 950
        child.emit('<Configure>')
        self.root.flush()
        self.assertEqual(self.area.canvas.options['scrollregion'], (0, 0, 400, 950))

    def test_dispose_cancels_work_and_preserves_unrelated_bindings(self):
        target = self.target()
        foreign_callback = Mock()
        other = target.bind('<FocusIn>', foreign_callback, add='+')
        self.area.bind_focus()
        self.area.reveal(target)
        pending = self.area._idle_id
        self.area._destroyed(SimpleNamespace(widget=target))
        self.assertFalse(self.area._closed)
        self.area._destroyed(SimpleNamespace(widget=self.area.frame))
        self.assertIn(pending, self.root.cancelled)
        self.assertFalse(self.root.pending)
        self.assertEqual(target.bindings['<FocusIn>'], [(other, foreign_callback)])
        self.assertFalse(self.area.reveal(target))
        self.area.bind_focus()
        self.area._schedule()
        self.area.dispose()
        self.assertFalse(self.root.pending)

    def test_invalid_minimum_is_rejected_before_creating_widgets(self):
        for invalid in (None, True, 0, -10, 2.5, '400'):
            with self.subTest(value=invalid):
                count = len(self.root.children)
                with self.assertRaises(ValueError):
                    ScrollArea(self.root, self.tk, self.ttk, min_width=invalid)
                self.assertEqual(len(self.root.children), count)


if __name__ == '__main__':
    unittest.main()

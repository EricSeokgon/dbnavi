"""Headless metric, sizing and geometry transitions; no GUI actions are invoked."""
from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dbnavi import studio_layout as layout


class FakeTk:
    def __init__(self, factor=1):
        self.scaling = factor * 96 / 72
        self.calls = []

    def call(self, *args):
        self.calls.append(args)
        if args != ('tk', 'scaling'):
            raise AssertionError('Layout must not change Tk scaling or call another operation')
        return self.scaling

    def splitlist(self, value):
        return tuple(value) if isinstance(value, (tuple, list)) else tuple(str(value).split())


class FakeWidget:
    def __init__(self, master=None, *, width=400, height=30, factor=1):
        self.master = master
        self.tk = master.tk if master is not None else FakeTk(factor)
        self.width, self.height = width, height
        self.requested_width, self.requested_height = width, height
        self.options = {'padding': (), 'borderwidth': 0, 'wraplength': 0,
                        'text': 'unchanged label', 'state': 'disabled'}
        self.bindings = {}
        self.pending = {}
        self.serial = 0
        self.exists = True
        self.grid_calls = []
        self.lift_calls = []
        self.configure_calls = []
        self.command = Mock(side_effect=AssertionError('Layout must not invoke a control'))

    def bind(self, sequence, callback, add=None):
        assert add == '+'
        self.serial += 1
        key = 'binding' + str(self.serial)
        self.bindings.setdefault(sequence, {})[key] = callback
        return key

    def unbind(self, sequence, identifier):
        self.bindings.get(sequence, {}).pop(identifier, None)

    def emit(self, sequence):
        for callback in list(self.bindings.get(sequence, {}).values()):
            callback(SimpleNamespace(widget=self))

    def after_idle(self, callback):
        self.serial += 1
        key = 'idle' + str(self.serial)
        self.pending[key] = callback
        return key

    def after_cancel(self, key):
        self.pending.pop(key, None)

    def flush(self):
        count = 0
        while self.pending:
            count += 1
            if count > 10:
                raise AssertionError('Layout did not settle')
            _, callback = self.pending.popitem()
            callback()
        return count

    def winfo_exists(self):
        return self.exists

    def winfo_width(self):
        return self.width

    def winfo_reqwidth(self):
        return self.requested_width

    def winfo_reqheight(self):
        return self.requested_height

    def winfo_pixels(self, value):
        return int(value)

    def cget(self, key):
        return self.options[key]

    def configure(self, **options):
        self.configure_calls.append(options)
        self.options.update(options)
        # Model a stretched allocation: requested size changes may generate a
        # new event but do not take control of the parent's allocated width.
        self.emit('<Configure>')

    def grid(self, **options):
        self.grid_calls.append(options)

    def lift(self, above):
        self.lift_calls.append(above)

    def grid_propagate(self, flag):
        self.propagating = flag

    def columnconfigure(self, column, **options):
        self.column = (column, options)

    def destroy(self):
        self.exists = False
        self.emit('<Destroy>')


class Screen(FakeWidget):
    def __init__(self, factor=1, screen=(1920, 1080)):
        super().__init__(factor=factor)
        self.screen = screen
        self.minimum = None
        self.initial = None

    def winfo_screenwidth(self):
        return self.screen[0]

    def winfo_screenheight(self):
        return self.screen[1]

    def minsize(self, width, height):
        self.minimum = (width, height)

    def geometry(self, value):
        self.initial = value


class StudioLayoutTests(unittest.TestCase):
    def test_import_keeps_tk_optional_for_non_gui_code(self):
        subprocess.run([sys.executable, '-c',
                        "import sys; import dbnavi.studio_layout; assert 'tkinter' not in sys.modules"],
                       check=True, capture_output=True, text=True)

    def test_reference_dpi_values_and_pixel_rounding(self):
        for dpi, expected_factor, expected_pixels in ((96, 1, 25), (120, 1.25, 31), (144, 1.5, 38)):
            root = Screen()
            root.tk.scaling = dpi / 72
            with self.subTest(dpi=dpi):
                self.assertAlmostEqual(layout.scale_factor(root), expected_factor)
                self.assertEqual(layout.pixels(root, 25), expected_pixels)
                self.assertEqual(layout.pixels(root, .01), 1)
                self.assertTrue(all(call == ('tk', 'scaling') for call in root.tk.calls))

    def test_invalid_metrics_are_rejected_before_geometry_changes(self):
        for value in (None, 'invalid', 0, -1, float('nan'), float('inf')):
            root = Screen()
            root.tk.scaling = value
            with self.subTest(scale=value), self.assertRaises(ValueError):
                layout.fit_window(root, preferred=(640, 320), minimum=(540, 280))
            self.assertIsNone(root.minimum)
            self.assertIsNone(root.initial)
        for value in (None, True, '25', 0, -1, float('nan'), float('inf')):
            with self.subTest(size=value), self.assertRaises(ValueError):
                layout.pixels(Screen(), value)

    def test_tree_rows_follow_rendered_font_and_use_durable_local_style(self):
        heights = []
        for factor, linespace in ((1, 17), (1.25, 21), (1.5, 26)):
            root = Screen(factor)
            style = Mock()
            ttk = SimpleNamespace(Style=Mock(return_value=style))
            measured = Mock()
            measured.metrics.return_value = linespace
            with patch('tkinter.font.Font', return_value=measured) as font:
                self.assertEqual(layout.configure_tree_style(root, ttk), 'Studio.Treeview')
            font.assert_called_once_with(root=root, font=('TkDefaultFont', 10))
            measured.metrics.assert_called_once_with('linespace')
            call = style.configure.call_args_list[0]
            height = call.kwargs['rowheight']
            heights.append(height)
            self.assertGreater(height, linespace)
            self.assertGreaterEqual(height, 25)
            self.assertEqual(call.args, ('Studio.Treeview',))
            self.assertEqual(call.kwargs['font'], ('TkDefaultFont', 10))
            self.assertEqual(style.configure.call_args_list[1].args, ('Studio.Treeview.Heading',))
            style.theme_use.assert_not_called()
        self.assertEqual(heights, sorted(set(heights)))

    def test_window_sizes_fit_screen_and_preserve_minimum_order(self):
        for factor in (1, 1.25, 1.5):
            for screen in ((1920, 1080), (1366, 768), (800, 600)):
                root = Screen(factor, screen)
                with self.subTest(factor=factor, screen=screen):
                    width, height, minimum_width, minimum_height = layout.fit_window(
                        root, preferred=(1180, 780), minimum=(900, 620))
                    self.assertGreaterEqual(width, minimum_width)
                    self.assertGreaterEqual(height, minimum_height)
                    self.assertGreater(minimum_width, 0)
                    self.assertGreater(minimum_height, 0)
                    self.assertLessEqual(width, screen[0] - layout.pixels(root, 32))
                    self.assertLessEqual(height, screen[1] - layout.pixels(root, 80))
                    self.assertEqual(root.minimum, (minimum_width, minimum_height))
                    self.assertEqual(root.initial, f'{width}x{height}')

    def test_window_tiny_screen_and_reversed_preference_are_bounded(self):
        root = Screen(screen=(8, 8))
        self.assertEqual(layout.fit_window(root, preferred=(640, 320), minimum=(540, 280)), (1, 1, 1, 1))
        root = Screen()
        self.assertEqual(layout.fit_window(root, preferred=(300, 200), minimum=(540, 280)),
                         (540, 280, 540, 280))
        root = Screen()
        for preferred, minimum in (((1,), (1, 2)), ((100, 200), (0, 200)), ('bad', (1, 2))):
            with self.assertRaises(ValueError):
                layout.fit_window(root, preferred=preferred, minimum=minimum)
        self.assertIsNone(root.initial)
        self.assertIsNone(root.minimum)

    def flow(self, frame, widgets, **options):
        with patch('tkinter.ttk.Frame', side_effect=lambda master: FakeWidget(master)):
            flow = layout.FlowRow(frame, widgets, **options)
        # Factory was captured by FlowRow, so later reflow keeps this fake.
        return flow

    def test_unequal_wrapped_rows_have_independent_columns(self):
        frame = FakeWidget(width=410)
        buttons = [FakeWidget(frame, width=width) for width in (100, 300, 300, 100)]
        flow = self.flow(frame, buttons)
        self.assertLessEqual(frame.flush(), 2)
        first, second, third, fourth = [button.grid_calls[-1]['in_'] for button in buttons]
        self.assertIs(first, second)
        self.assertIs(third, fourth)
        self.assertIsNot(first, third)
        self.assertEqual(len(flow._rows), 2)
        self.assertEqual(frame.options['width'], 300)
        self.assertEqual(frame.options['height'], 65)
        self.assertFalse(frame.propagating)
        for button in buttons:
            self.assertIs(button.master, frame)
            self.assertIs(button.lift_calls[-1], button.grid_calls[-1]['in_'])
            self.assertEqual(button.options['state'], 'disabled')
            button.command.assert_not_called()

    def test_resize_rehomes_same_controls_and_removes_empty_rows(self):
        frame = FakeWidget(width=410)
        buttons = [FakeWidget(frame, width=width) for width in (100, 300, 300, 100)]
        flow = self.flow(frame, buttons)
        frame.flush()
        obsolete = flow._rows[1]
        frame.width = 900
        frame.emit('<Configure>')
        frame.flush()
        self.assertEqual(len(flow._rows), 1)
        self.assertFalse(obsolete.exists)
        self.assertEqual(frame.options['height'], 30)
        self.assertEqual([button.grid_calls[-1]['column'] for button in buttons], list(range(4)))
        frame.width = 200
        frame.emit('<Configure>')
        frame.flush()
        self.assertEqual(len(flow._rows), 4)
        self.assertEqual(frame.options['height'], 135)
        for button in buttons:
            self.assertTrue(button.exists)
            self.assertEqual(button.options['text'], 'unchanged label')
            button.command.assert_not_called()

    def test_flow_gap_padding_and_empty_content_keep_positive_dimensions(self):
        frame = FakeWidget(width=200, factor=1.5)
        frame.options.update(padding=(4, 3, 6, 5), borderwidth=1)
        buttons = [FakeWidget(frame, width=100, height=20) for _ in range(2)]
        flow = self.flow(frame, buttons, gap=5)
        frame.flush()
        self.assertEqual(len(flow._rows), 2)
        self.assertEqual(frame.options['width'], 112)
        self.assertEqual(frame.options['height'], 58)
        empty = FakeWidget()
        self.flow(empty, [])
        empty.flush()
        self.assertEqual((empty.options['width'], empty.options['height']), (1, 1))

    def test_pending_reflows_coalesce_and_destroy_cancels_only_owned_bindings(self):
        frame = FakeWidget()
        existing = Mock()
        identifier = frame.bind('<Configure>', existing, add='+')
        flow = self.flow(frame, [FakeWidget(frame, width=80)])
        for _ in range(10):
            frame.emit('<Configure>')
        self.assertEqual(len(frame.pending), 1)
        frame.destroy()
        self.assertFalse(frame.pending)
        self.assertEqual(frame.bindings['<Configure>'], {identifier: existing})
        flow.refresh()
        flow.close()
        self.assertFalse(frame.pending)
        self.assertFalse(frame.configure_calls)

    def test_foreign_or_duplicate_flow_controls_are_rejected_without_layout(self):
        frame, foreign = FakeWidget(), FakeWidget()
        owned = FakeWidget(frame)
        for widgets in ([owned, owned], [foreign]):
            with self.assertRaises(ValueError):
                self.flow(frame, widgets)
        self.assertFalse(frame.pending)
        self.assertFalse(frame.configure_calls)

    def test_stretched_label_resize_settles_without_text_or_state_mutation(self):
        label = FakeWidget(width=300)
        binding = layout.wrap_label(label, padding=0)
        self.assertLessEqual(label.flush(), 2)
        self.assertEqual(label.options['wraplength'], 300)
        self.assertEqual(len(label.configure_calls), 1)
        for _ in range(6):
            label.emit('<Configure>')
        self.assertLessEqual(label.flush(), 1)
        self.assertEqual(len(label.configure_calls), 1)
        label.width = 180
        label.emit('<Configure>')
        self.assertLessEqual(label.flush(), 2)
        self.assertEqual(label.options['wraplength'], 180)
        self.assertEqual(label.options['text'], 'unchanged label')
        self.assertEqual(label.options['state'], 'disabled')
        label.command.assert_not_called()
        binding.close()

    def test_label_waits_for_allocation_and_uses_scaled_total_padding(self):
        label = FakeWidget(width=1, factor=1.5)
        binding = layout.wrap_label(label, padding=8)
        label.flush()
        self.assertFalse(label.configure_calls)
        label.width = 200
        label.emit('<Configure>')
        label.flush()
        self.assertEqual(label.options['wraplength'], 188)
        label.width = 20
        binding.refresh()
        label.destroy()
        self.assertFalse(label.pending)
        self.assertEqual(label.options['wraplength'], 188)


if __name__ == '__main__':
    unittest.main()

"""Deterministic wheel, event coalescing and thumb tests without a display."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from smooth_scroll import PixelScroll


class ScrollTests(TestCase):
    def setUp(self):
        self.y=0
        self.bottom=187
        self.frames={}
        self.canvas=Mock()
        self.canvas.tk.splitlist.return_value=("0","0","310","287")
        self.canvas.winfo_height.return_value=100
        self.canvas.canvasy.side_effect=lambda x:self.y
        self.canvas.yview_scroll.side_effect=self.apply
        self.canvas.after.side_effect=self.schedule
        self.canvas.after_cancel.side_effect=self.frames.pop
        self.controller=PixelScroll(self.canvas,25)
        self.clock=patch("smooth_scroll.time.monotonic",return_value=0)
        self.now=self.clock.start()
        self.addCleanup(self.clock.stop)

    def apply(self,delta,unit):
        self.assertEqual(unit,"units")
        self.y+=delta
        self.assertTrue(0<=self.y<=self.bottom)

    def schedule(self,delay,callback):
        self.assertFalse(self.frames)
        self.frames[1]=callback
        return 1

    def frame(self):
        self.now.return_value+=.016
        self.frames.pop(1)()

    def settle(self):
        positions=[self.y]
        while self.frames:
            self.frame()
            positions.append(self.y)
            self.assertLess(len(positions),32)
        return positions

    def wheel(self,delta):
        self.assertEqual(self.controller.wheel(SimpleNamespace(delta=delta,num=0)),"break")

    def test_precision_matches_a_single_detent(self):
        for delta in (1,8,15,30,60,120):
            self.y=0
            for _ in range(120//delta):self.wheel(-delta)
            positions=self.settle()
            self.assertEqual(self.y,25)
            self.assertGreater(len(positions),3)
            self.assertEqual(sorted(set(positions)),positions)

    def test_partial_deltas_accumulate_between_frames(self):
        for _ in range(120):
            self.wheel(-1)
            self.settle()
        self.assertEqual(self.y,25)
        self.y=80
        self.wheel(-120)
        self.settle()
        self.assertEqual(self.y,105)

    def test_reversal_and_edges(self):
        self.wheel(-1200)
        self.frame()
        held=self.y
        self.wheel(120)
        self.assertEqual(self.settle()[-1],held-25)
        self.wheel(-2400)
        self.assertEqual(self.settle()[-1],self.bottom)
        self.wheel(-1200)
        self.assertFalse(self.frames)
        self.wheel(1200)
        self.assertEqual(self.settle()[-1],0)

    def test_manual_drag_and_destroy_cancel_pending_movement(self):
        self.wheel(-120)
        self.controller.command("moveto","0.75")
        self.canvas.yview.assert_called_once_with("moveto","0.75")
        self.assertFalse(self.frames)
        self.controller.wheel(SimpleNamespace(num=5))
        self.assertTrue(self.frames)
        self.controller.stop()
        self.assertFalse(self.frames)
        self.canvas.winfo_height.return_value=300
        self.wheel(-120)
        self.assertFalse(self.frames)

"""Native axis editor drafts use the same constraints as file and map editing."""
import unittest
from axis_editor import Breakpoints


class TestBreakpoints(unittest.TestCase):
    def test_invalid_number(self):
        for bad in ("nan","-3","", "1e400", "3.2.1"):
            with self.subTest(bad=bad):
                points=Breakpoints([0,1,2])
                points.text[1]=bad
                points.validate()
                self.assertEqual(set(points.errors), {1})
                with self.assertRaises(ValueError):
                    points.checked()

    def test_invalid_order_identifies_edited_cell(self):
        for bad in ("10","40","65"):
            points=Breakpoints([10,20,40])
            points.text[1]=bad
            points.validate()
            self.assertEqual(set(points.errors), {1})
            with self.assertRaises(ValueError):
                points.checked()
            points.reset()
            self.assertEqual(points.checked(),[10,20,40])
            self.assertFalse(points.changed or points.errors)

    def test_paste_sheet_or_slice(self):
        points=Breakpoints([0,1,2,3])
        self.assertEqual(points.paste("5\t10\r\n20\t30\r\n",3),0)
        self.assertEqual(points.checked(),[5,10,20,30])
        self.assertEqual(points.paste("8.6, 12",1),1)
        self.assertEqual(points.checked(),[5,8.6,12,30])
        self.assertEqual(points.paste("25",3),3)
        self.assertEqual(points.checked(),[5,8.6,12,25])

    def test_failed_paste_is_atomic(self):
        points=Breakpoints([10,20,30])
        for text,pos in [("5",None),("1,2,3,4",0),("1 2",2),("NaN",0),("bad",1),("-1",0),("",0)]:
            with self.assertRaises(ValueError):
                points.paste(text,pos)
            self.assertEqual(points.text,["10","20","30"])
            self.assertFalse(points.changed)

    def test_precise_roundtrip(self):
        values=[0.000001,13.335051525566703,24.52,55.007,8000.0]
        points=Breakpoints(values)
        points.paste("\t".join(points.text))
        self.assertEqual(points.checked(), values)
        self.assertFalse(points.changed)

    def test_full_range(self):
        values=list(range(128))
        points=Breakpoints(values)
        points.paste("125.5 126.5",126)
        self.assertEqual(points.changed,{126,127})
        self.assertEqual(points.checked()[-2:],[125.5,126.5])

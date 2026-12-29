import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import appearance
from display_config import channel_color
from test_realtime_plot import FakeCanvas
from realtime_plot import RetainedPlot


class SharedColors(unittest.TestCase):
    def test_defaults_and_saved_colors(self):
        original=appearance.normalize({})
        self.assertEqual(channel_color(original["channel_colors"],"rpm"),"#ffffff")
        override={"rpm":"#55AACC","map":"red","bad_key":"#123456","tps":"#ffffff",
                  "loop":"#32fcc3","ign":None,"dyno_rpm":"#ffcc44"}
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"settings.json"
            appearance.save({**original,"channel_colors":override},path)
            result=appearance.load(path)
        self.assertEqual(result["channel_colors"],{"rpm":"#55aacc","loop":"#32fcc3","dyno_rpm":"#ffcc44"})
        self.assertFalse(original["channel_colors"])
        self.assertFalse(appearance.normalize({"channel_colors":["red"]})["channel_colors"])

    def test_retained_lines_in_multiple_groups(self):
        c=FakeCanvas()
        plot=RetainedPlot(c,"grid","label","font")
        groups=[{"name":"A","channels":["rpm","map"]},{"name":"B","channels":["rpm"]}]
        rows=[{"_t":i,"rpm":1400+i*300,"map":36+i*10} for i in range(3)]
        def render():
            plot.prepare_groups(600,520,groups)
            paths,colors=plot.project_groups(rows,2,3)
            plot.render(paths,colors,"Live")
        render()
        first=plot.created_lines
        for wanted,overrides in (("#7bbaff",{"rpm":"#7bbaff"}),("#ffffff",{})):
            plot.set_colors(overrides)
            render()
            for group in (0,1):
                self.assertEqual(c.items[plot.group_labels[group,"rpm"]][1]["fill"],wanted)
                self.assertEqual(c.items[plot.pool[f"g{group}:rpm"][0]][1]["fill"],wanted)
            self.assertEqual(c.items[plot.group_labels[0,"map"]][1]["fill"],"#ffffff")
            self.assertEqual(plot.created_lines,first)

if __name__=="__main__":unittest.main()

import unittest
import appearance
import font_style
class TypographyTest(unittest.TestCase):
    def test_font_locked_even_for_legacy_preferences(self):
        self.assertEqual(appearance.normalize({})["face"],font_style.SPORT)
        for face in ("Arial","Segoe UI","Consolas","Tahoma","invalid",None):
            self.assertEqual(appearance.normalize({"face":face})["face"],font_style.SPORT)
        self.assertEqual(font_style.FACES,(font_style.SPORT,))
    def test_same_style_for_every_element(self):
        self.assertEqual(font_style.font_spec(9),(font_style.SPORT,9,"bold italic"))
        self.assertEqual(font_style.heading("Segoe UI",14),(font_style.SPORT,14,"bold italic"))
        for bold in (True,False):
            self.assertEqual(font_style.slant("Arial",bold),"italic")
    def test_bundled_fonts_and_license(self):
        self.assertTrue((font_style.FONT_DIR/"BarlowCondensed_700Bold_Italic.ttf").is_file())
        self.assertIn("SIL OPEN FONT LICENSE",(font_style.FONT_DIR/"OFL.txt").read_text())

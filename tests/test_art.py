import tempfile
import unittest

from wavenine.art import Art

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


class Pictures(unittest.TestCase):
    def test_save_replace_remove(self):
        art = Art(tempfile.mkdtemp() + "/art")
        self.assertEqual(art.versions(), {})
        self.assertTrue(art.save("melee", PNG))
        self.assertTrue(art.save("melee", b"\xff\xd8\xff" + b"y" * 20))
        self.assertEqual(art.read("melee")[1], "image/jpeg")
        self.assertEqual(len(list(art.folder.iterdir())), 1)
        art.remove("melee")
        self.assertIsNone(art.read("melee"))

    def test_rejects_other_files_and_names(self):
        art = Art(tempfile.mkdtemp())
        self.assertFalse(art.save("melee", b"<svg onload=alert(1)>"))
        self.assertFalse(art.save("../reps", PNG))
        self.assertIsNone(art.read("../reps"))

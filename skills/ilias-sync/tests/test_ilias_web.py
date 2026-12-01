"""ilias_web.add_to_favorites: finds the favorite link in both <a href> and button attributes; only clicks the one for this course (crs)."""
import unittest
from unittest import mock

from isync import ilias_web

BTN = ('<button data-action="ilias.php?baseClass=ilrepositorygui&amp;cmd=addToDesk&amp;ref_id=29&amp;type=frm'
       '&amp;item_ref_id=2907">x</button>'
       '<button data-action="ilias.php?baseClass=ilrepositorygui&amp;cmd=addToDesk&amp;ref_id=29&amp;item_ref_id=29'
       '&amp;type=crs">Zu Favoriten hinzufügen</button>')


class Favorites(unittest.TestCase):
    def test_button_attribute(self):
        with mock.patch.object(ilias_web, "fetch", return_value=("", "")) as f:
            self.assertTrue(ilias_web.add_to_favorites(29, BTN, "c"))
        url = f.call_args[0][0]
        self.assertIn("item_ref_id=29&type=crs", url)
        self.assertNotIn("&amp;", url)

    def test_plain_link_and_already_favorite(self):
        a = '<a href="ilias.php?cmd=addToDesk&item_ref_id=7&type=crs">Fav</a>'
        with mock.patch.object(ilias_web, "fetch", return_value=("", "")):
            self.assertTrue(ilias_web.add_to_favorites(7, a, "c"))
        rm = '<button data-action="ilias.php?cmd=removeFromDesk&amp;item_ref_id=7&amp;type=crs">x</button>'
        self.assertFalse(ilias_web.add_to_favorites(7, rm, "c"))

    def test_other_ref_not_clicked(self):
        page = '<a href="ilias.php?cmd=addToDesk&item_ref_id=290&type=crs">Fav</a>'
        with self.assertRaises(ilias_web.WebError):
            ilias_web.add_to_favorites(29, page, "c")


if __name__ == "__main__":
    unittest.main()

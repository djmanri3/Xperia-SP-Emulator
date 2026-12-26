import unittest
from unittest.mock import patch

from backend import artwork


class ArtworkTests(unittest.TestCase):
    rows = ('Row: 0 album_id=1, artist=Artist, title=Song\r\n'
            'Row: 1 album_id=2, artist=Ártist, title=Song - Remix\r\n')

    def test_thumbnail_paths(self):
        for root, shell in [('/storage/sdcard0', '/storage/sdcard0'), ('/storage/emulated/0', '/sdcard')]:
            row = 'Row: 0 album_art=' + root + artwork.THUMBS + '123'
            self.assertEqual(artwork.thumbnail_path(row), shell + artwork.THUMBS + '123')
            for suffix in ('/../private', '.jpg', '\nRow: 1', ';id'):
                self.assertIsNone(artwork.thumbnail_path(row + suffix))

    def test_exact_album(self):
        self.assertEqual(artwork.album_id(self.rows, 'Ártist - Song - Remix'), '2')
        self.assertIsNone(artwork.album_id(self.rows, 'Artist - Song - Remix'))

    def test_ambiguous_release(self):
        rows = self.rows + 'Row: 2 album_id=3, artist=Artist, title=Song'
        self.assertIsNone(artwork.album_id(rows, 'Artist - Song'))

    def test_cover_path_is_track_specific(self):
        first = artwork.cover_path('../one')
        self.assertEqual(first.parent, artwork.IPC)
        self.assertNotEqual(first, artwork.cover_path('../two'))

    @patch('backend.artwork.subprocess.run')
    @patch('backend.artwork.query')
    def test_reject_unrelated_file(self, query, run):
        query.side_effect = [self.rows, 'Row: 0 album_art=/storage/sdcard0/other.jpg']
        artwork.fetch('Artist - Song')
        run.assert_not_called()

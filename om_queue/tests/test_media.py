from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tools.binary import BinaryBytes

from .common import QueueCommon

PNG = bytes.fromhex(
    '89504e470d0a1a0a0000000d4948445200000001000000010806000000' '1f15c489'
    '0000000d49444154789c6360f8cf500f0003860180b4a5d3a60000000049454e44ae426082')


@tagged('post_install', '-at_install')
class TestDisplayMedia(HttpCase, QueueCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = cls.queue._today()

    def add(self, **values):
        return self.env['om.queue.media'].create({'name': "Media", 'queue_id': self.queue.id, **values})

    def shown(self):
        return [item['key'].split('-')[0] for item in self.queue._display_data()['media']['items']]

    def test_layout_and_dates(self):
        image = self.add(image=BinaryBytes(PNG))
        self.assertEqual(self.queue._display_data()['media']['layout'], 'none')
        self.assertFalse(self.shown(), "Off until a layout is chosen.")
        self.queue.media_layout = 'side'
        self.add(image=BinaryBytes(PNG), date_to=self.today - timedelta(days=1))
        self.add(image=BinaryBytes(PNG), date_from=self.today + timedelta(days=1))
        video = self.add(media_type='youtube', youtube_url="https://youtu.be/aqz-KE-bpKQ?t=3", sequence=1)
        self.assertEqual(self.shown(), [str(video.id), str(image.id)])
        self.assertEqual(video.youtube_id, 'aqz-KE-bpKQ')

    def test_refused_content(self):
        for values in (
            {'media_type': 'image'},
            {'media_type': 'youtube', 'youtube_url': "https://example.com/watch?v=aqz-KE-bpKQ"},
            {'media_type': 'video', 'video': BinaryBytes(b'x'), 'video_filename': "film.avi"},
            {'image': BinaryBytes(PNG), 'seconds': 0},
            {'image': BinaryBytes(PNG), 'date_from': self.today, 'date_to': self.today - timedelta(days=1)},
        ):
            with self.subTest(values=values), self.assertRaises(ValidationError), self.env.cr.savepoint():
                self.add(**values)

    def test_files_of_the_display_only(self):
        self.queue.media_layout = 'full'
        video = self.add(media_type='video', video=BinaryBytes(b'0123456789' * 20), video_filename="film.mp4")
        old = self.add(image=BinaryBytes(PNG), date_to=self.today - timedelta(days=1))
        other_queue = self.queue.create({'name': "Other", 'tz': 'UTC', 'media_layout': 'side'})
        other = self.add(image=BinaryBytes(PNG), queue_id=other_queue.id)
        url = f"/queue/{self.queue.id}/display/{self.queue.access_token}/media"
        response = self.url_open(f"{url}/{video.id}", headers={'Range': 'bytes=0-9'})
        self.assertEqual((response.status_code, response.content), (206, b'0123456789'))
        self.assertEqual(response.headers['Content-Type'], 'video/mp4')
        for media in (old, other):
            self.assertEqual(self.url_open(f"{url}/{media.id}").status_code, 404)
        self.assertEqual(self.url_open(f"/queue/{self.queue.id}/display/wrong/media/{video.id}").status_code, 404)
        self.queue.media_layout = 'none'
        self.assertEqual(self.url_open(f"{url}/{video.id}").status_code, 404)

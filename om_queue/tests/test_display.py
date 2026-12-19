import json

from odoo.tests import HttpCase, tagged

from .common import QueueCommon


@tagged('post_install', '-at_install')
class TestDisplay(HttpCase, QueueCommon):

    def setUp(self):
        super().setUp()
        self.token = self.issue(self.general, partner=self.partner, note="Allergic to penicillin", origin="SO042")
        self.counter_1.call_next()
        self.url = f"/queue/{self.queue.id}/display/{self.queue.access_token}"

    def test_display_page(self):
        response = self.url_open(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn('om_queue.display', response.text)

    def test_display_rejects_wrong_key(self):
        key = self.queue.access_token
        for url in (f"/queue/{self.queue.id}/display/wrong-key", f"/queue/{self.queue.id}/display/{key}x",
                    f"/queue/{self.queue.id + 1000}/display/{key}"):
            self.assertEqual(self.url_open(url).status_code, 404, url)
        response = self.url_open(f"/queue/{self.queue.id}/display/wrong-key/data", data=json.dumps({'params': {}}),
                                 headers={'Content-Type': 'application/json'})
        self.assertNotIn('result', response.json())
        self.assertEqual(response.json()['error']['data']['name'], 'werkzeug.exceptions.NotFound')
        self.queue.action_new_display_link()
        self.assertEqual(self.url_open(self.url).status_code, 404, "A new link replaces the old one.")

    def test_display_data_without_personal_data(self):
        response = self.url_open(f"{self.url}/data", data=json.dumps({'params': {}}),
                                 headers={'Content-Type': 'application/json'})
        self.assertEqual(response.status_code, 200)
        data = response.json()['result']
        self.assertEqual(data['serving'][0]['number'], 'A-001')
        self.assertEqual(data['serving'][0]['counter'], 'Counter 1')
        text = response.text
        for private in (self.partner.name, "555 0100", "penicillin", "SO042"):
            self.assertNotIn(private, text)
        self.assertEqual(set(data['serving'][0]), {
            'id', 'number', 'spoken', 'service', 'color', 'counter', 'state', 'calls', 'called_at'})

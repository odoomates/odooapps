from odoo.tests import HttpCase, tagged

from odoo.addons.om_appointment.tests.common import AppointmentCommon


@tagged('post_install', '-at_install')
class TestAppointmentWebsite(AppointmentCommon, HttpCase):
    def test_page_of_a_website(self):
        url = f'/appointment/{self.type.slug}'
        here = self.env['website'].search([], limit=1)
        other = self.env['website'].create({'name': "Other", 'domain': 'https://other.example.com'})
        self.assertEqual(self.url_open(url).status_code, 200)
        self.assertIn(url, self.url_open('/appointment').text)
        self.assertIn(url, self.url_open('/appointment/snippet/cards').text)
        self.type.website_id = other
        self.assertEqual(self.type.share_url, f'https://other.example.com{url}')
        self.assertEqual(self.url_open(url).status_code, 404)
        self.assertNotIn(url, self.url_open('/appointment').text)
        self.assertNotIn(url, self.url_open('/appointment/snippet/cards').text)
        self.assertNotIn(url, self.url_open(f'/appointment/snippet/cards?type_id={self.type.id}').text)
        self.type.website_id = here
        self.assertEqual(self.url_open(url).status_code, 200)

    def test_block_of_one_type(self):
        other = self.type.copy({'is_published': True})
        self.type.is_listed = False
        text = self.url_open(f'/appointment/snippet/cards?type_id={self.type.id}').text
        self.assertIn(f'/appointment/{self.type.slug}"', text)
        self.assertNotIn(f'/appointment/{other.slug}"', text)
        self.type.is_published = False
        self.assertNotIn(self.type.slug, self.url_open(f'/appointment/snippet/cards?type_id={self.type.id}').text)

    def test_search_engines(self):
        self.type.description = "<p>A first talk about your garden</p>"
        self.assertIn(
            "A first talk about your garden", self.url_open(f'/appointment/{self.type.slug}').text.split('</head>')[0]
        )
        self.env['ir.attachment'].search([('url', '=like', '/sitemap%')]).unlink()
        hidden = self.type.copy({'is_published': True, 'is_listed': False})
        text = self.url_open('/sitemap.xml').text
        self.assertIn(f'/appointment/{self.type.slug}<', text)
        self.assertNotIn(hidden.slug, text)
        self.assertTrue(self.env.ref('om_appointment_website.website_menu_appointment'))

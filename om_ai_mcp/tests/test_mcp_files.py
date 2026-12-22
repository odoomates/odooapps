import base64
import io
import time
import zipfile

from odoo.tests import TransactionCase, tagged

from .common import McpCommon

PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')


def docx(text):
    """A small Word file."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types/>')
        archive.writestr('word/document.xml', (
            '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>') % text)
    return buffer.getvalue()


@tagged('post_install', '-at_install')
class TestMcpFiles(McpCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._mcp_setup()
        Attachment = cls.env['ir.attachment']
        values = {'res_model': 'res.partner', 'res_id': cls.partner.id}
        cls.text_file = Attachment.create(dict(values, name='notes.txt', raw=b'plain notes', mimetype='text/plain'))
        cls.image = Attachment.create(dict(values, name='dot.png', raw=PNG, mimetype='image/png'))
        cls.binary = Attachment.create(dict(values, name='data.bin', raw=b'\x00\x01\x02' * 10,
                                            mimetype='application/octet-stream'))
        cls.word = Attachment.create(dict(
            values, name='letter.docx', raw=docx('Dear customer, thank you'),
            mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document'))

    def read(self, **arguments):
        error, data, info, result = self.call('read_attachment', arguments)
        self.assertFalse(error, data)
        return data, result

    def test_text_and_image(self):
        data, _result = self.read(attachment_id=self.text_file.id)
        self.assertEqual(data['text'], 'plain notes')
        data, result = self.read(uri='odoo://attachment/%s' % self.image.id)
        self.assertEqual(result['content'][1]['type'], 'image')
        self.assertEqual(result['content'][1]['mimeType'], 'image/png')
        self.assertNotIn('image', data)

    def test_office_text_or_link(self):
        data, _result = self.read(attachment_id=self.word.id)
        Tool = self.env['om.ai.tool'].with_user(self.mcp_user).with_context(om_mcp_key_id=self.key_id)
        if Tool._mcp_indexation():
            self.assertIn('Dear customer', data['text'])
        else:
            self.assertIn('/mcp/file/', data['url'])
            self.assertIn('attachment_indexation', data['note'])

    def test_other_files_give_a_link(self):
        data, _result = self.read(attachment_id=self.binary.id)
        self.assertNotIn('text', data)
        self.assertIn('/mcp/file/%s/%s/' % (self.binary.id, self.mcp_user.id), data['url'])

    def test_link_and_signature(self):
        self._param('om_ai_mcp.link_hours', 5000)
        data, _result = self.read(attachment_id=self.text_file.id, format='link')
        self.assertNotIn('text', data)
        attachment_id, user_id, expires, signature = data['url'].split('/mcp/file/')[1].split('/')
        # clamped at 42 days
        self.assertLessEqual(int(expires), time.time() + 1008 * 3600 + 5)
        Tool = self.env['om.ai.tool']
        self.assertTrue(Tool._mcp_check_link(attachment_id, user_id, expires, signature))
        self.assertFalse(Tool._mcp_check_link(self.image.id, user_id, expires, signature))
        self.assertFalse(Tool._mcp_check_link(attachment_id, self.manager.id, expires, signature))
        self.assertFalse(Tool._mcp_check_link(attachment_id, user_id, int(expires) + 1, signature))
        self.assertFalse(Tool._mcp_check_link(attachment_id, user_id, expires, signature[:-1] + 'x'))
        old = int(time.time()) - 10
        self.assertFalse(Tool._mcp_check_link(attachment_id, user_id, old,
                                              Tool._mcp_link_signature(attachment_id, user_id, old)))

    def test_blob_and_caps(self):
        data, result = self.read(attachment_id=self.binary.id, format='blob')
        resource = result['content'][1]
        self.assertEqual(resource['type'], 'resource')
        self.assertEqual(base64.b64decode(resource['resource']['blob']), b'\x00\x01\x02' * 10)
        self._param('om_ai.tool_attachment_kb', 1)
        big = self.env['ir.attachment'].create({
            'name': 'big.bin', 'raw': b'x' * 3000, 'mimetype': 'application/octet-stream',
            'res_model': 'res.partner', 'res_id': self.partner.id})
        error, data, _info, _result = self.call('read_attachment', {'attachment_id': big.id, 'format': 'blob'})
        self.assertTrue(error)
        self.assertIn('format link', data)
        error, data, _info, _result = self.call('read_attachment', {'attachment_id': big.id, 'format': 'zip'})
        self.assertTrue(error)

    def test_rights(self):
        """Files of models AI apps may not read, or of records the user may not read, are refused."""
        currency = self.env['ir.attachment'].create({
            'name': 'c.txt', 'raw': b'x', 'res_model': 'res.currency', 'res_id': self.env.company.currency_id.id})
        error, _data, info, _result = self.call('read_attachment', {'attachment_id': currency.id})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')
        # a contact of a company the user is not in
        other = self.env['res.company'].create({'name': 'Hidden Company'})
        hidden_partner = self.env['res.partner'].create({'name': 'Hidden', 'company_id': other.id})
        hidden = self.env['ir.attachment'].create({
            'name': 'h.txt', 'raw': b'hidden', 'res_model': 'res.partner', 'res_id': hidden_partner.id})
        error, _data, info, _result = self.call('read_attachment', {'attachment_id': hidden.id})
        self.assertTrue(error)
        self.assertEqual(info['status'], 'denied')

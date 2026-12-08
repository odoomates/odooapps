from lxml import etree

from odoo import http
from odoo.http import request

IMAGES = ('store', 'method', 'integration', 'bearer', 'activate')
SVG_TEXT = '{http://www.w3.org/2000/svg}text'


def _fit_labels(translated, english):
    """ The picture ``translated`` with each label longer than its English text made smaller, so
    that it keeps the room the English label has. """
    root = etree.fromstring(translated.encode())
    english_labels = etree.fromstring(english.encode()).iter(SVG_TEXT)
    for label, original in zip(root.iter(SVG_TEXT), english_labels):
        size, text, length = label.get('font-size'), (label.text or '').strip(), len((original.text or '').strip())
        if size and length and len(text) > length:
            label.set('font-size', f'{float(size) * length / len(text):.2f}')
    return etree.tostring(root, encoding='unicode')


class OmMagentoSetupImages(http.Controller):

    @http.route('/om_magento/setup_img/<string:name>.svg', type='http', auth='user', readonly=True)
    def setup_image(self, name):
        """ A picture of the setup wizard, in the language of the user. """
        if name not in IMAGES:
            raise request.not_found()
        qweb = request.env['ir.qweb']
        template = f'om_magento.setup_img_{name}'
        svg = str(qweb._render(template))
        if not (request.env.lang or 'en_US').startswith('en'):
            svg = _fit_labels(svg, str(qweb.with_context(lang='en_US')._render(template)))
        return request.make_response(svg, headers=[('Content-Type', 'image/svg+xml'),
                                                   ('Cache-Control', 'private, max-age=3600')])

from datetime import date, datetime

from odoo.tests import BaseCase, tagged

from odoo.addons.om_l10n_de_datev.models import datev_format as fmt


@tagged('post_install', '-at_install')
class TestDatevFormat(BaseCase):

    def values(self, **kw):
        return dict(consultant=29098, client=55003, fy_start=date(2026, 1, 1), account_length=4,
                    date_from=date(2026, 10, 1), date_to=date(2026, 10, 31), label='Odoo 10/2026', locked=True,
                    currency='EUR', chart='03', user='admin', created=datetime(2026, 11, 2, 9, 5, 7, 123000), **kw)

    def test_header_like_datev_sample(self):
        """ The header has the 31 fields of the format description, in the layout of DATEV's sample files. """
        booking = ';'.join(fmt.header('booking', self.values()))
        self.assertEqual(booking, '"EXTF";700;21;"Buchungsstapel";13;20261102090507123;;"RE";"admin";"";29098;55003;'
                                  '20260101;4;20261001;20261031;"Odoo 10/2026";"";1;0;1;"EUR";;"";;;"03";;;"";""')
        partner = ';'.join(fmt.header('partner', self.values()))
        self.assertEqual(partner, '"EXTF";700;16;"Debitoren/Kreditoren";5;20261102090507123;;"RE";"admin";"";29098;'
                                  '55003;20260101;4;;;"";"";;;;"";;"";;;"03";;;"";""')
        self.assertEqual(len(fmt.BOOKING_COLUMNS), 125)
        self.assertEqual(len(fmt.PARTNER_COLUMNS), 254)
        self.assertEqual(len(fmt.ACCOUNT_COLUMNS), 4)

    def test_values(self):
        self.assertEqual(fmt.amount(-1234.5), '1234,50')
        self.assertEqual(fmt.amount(0.005), '0,01')
        self.assertEqual(fmt.belegfeld('RE 2026.0815/ä'), 'RE-2026-0815/a')
        self.assertEqual(len(fmt.belegfeld('X' * 40)), 36)
        text = fmt.render('account', fmt.header('account', self.values()), [{1: '8400', 2: 'Erlöse "19 %"\n'}])
        self.assertIn('8400;"Erlöse ""19 %""";"";""\r\n', text)
        data, replaced = fmt.encode('Fräsen € → x', 'cp1252')
        self.assertEqual(data, 'Fräsen € ? x'.encode('cp1252'))
        self.assertEqual(replaced, ['→'])

    def test_checker_finds_errors(self):
        """ The checker refuses what the format description refuses. """
        head = fmt.header('booking', self.values())
        good = {1: '10,00', 2: 'S', 7: '10000', 8: '8400', 9: '3', 10: '0310', 11: 'RE-1', 14: 'Text'}
        self.assertEqual(fmt.check(fmt.render('booking', head, [good]))[0], [])
        cases = {
            1: ('0,00', 'Umsatz'), 2: ('X', 'Soll/Haben'), 8: ('10000', 'Gegenkonto'), 10: ('31102026', 'Belegdatum'),
            11: ('RE 1', 'Belegfeld 1'), 9: ('AB', 'BU-Schlüssel'), 115: ('03102026', 'Leistungsdatum'),
        }
        for column, (value, heading) in cases.items():
            errors, _rows = fmt.check(fmt.render('booking', head, [{**good, column: value}]))
            self.assertTrue(errors, (column, value))
            if heading:
                self.assertIn(heading, ' '.join(e[1] for e in errors))
        broken = fmt.render('booking', head[:-1], [good])
        self.assertIn('fields instead', ' '.join(e[2] for e in fmt.check(broken)[0]))
        self.assertTrue(fmt.check(fmt.render('booking', head, [good]).replace('\r\n', '\n'))[0])

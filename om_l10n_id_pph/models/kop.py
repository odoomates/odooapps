from odoo import api, fields, models

ARTICLES = [
    ('pph22', 'PPh 22'),
    ('pph23', 'PPh 23'),
    ('pph26', 'PPh 26'),
    ('pph42', 'PPh 4(2)'),
    ('pph15', 'PPh 15'),
]

# Facility codes of the Coretax reference list (BPPU / BPNR converters, column "Kode Fasilitas").
FACILITIES = [
    ('N/A', 'N/A - No facility'),
    ('TaxExAr22', 'SKB - Exemption from PPh 22'),
    ('TaxExAr23', 'SKB - Exemption from PPh 23'),
    ('TaxExIntDep', 'SKB - Exemption on deposit and savings interest'),
    ('TaxExIntPhtb', 'SKB - Exemption on the transfer of land and buildings'),
    ('DTP', 'DTP - Borne by the government'),
    ('PP23', 'PP 23 / PP 55 - Final rate for small businesses'),
    ('COD', 'SKD - Certificate of domicile (tax treaty)'),
    ('ETC', 'Other facility'),
]

# Withholding effect of a facility: 'zero' = nothing withheld, 'rate' = the facility's own rate.
FACILITY_EFFECT = {
    'TaxExAr22': 'zero', 'TaxExAr23': 'zero', 'TaxExIntDep': 'zero', 'TaxExIntPhtb': 'zero', 'DTP': 'zero',
    'PP23': 'rate', 'COD': 'rate', 'ETC': 'rate',
}

# Articles a facility applies to when no tax object code is listed on it.
FACILITY_ARTICLES = {
    'TaxExAr22': ('pph22',),
    'TaxExAr23': ('pph23',),
    'TaxExIntDep': ('pph42',),
    'TaxExIntPhtb': ('pph42',),
    'DTP': ('pph22', 'pph23', 'pph26', 'pph42', 'pph15'),
    'PP23': ('pph22', 'pph23', 'pph42'),
    'COD': ('pph26',),
    'ETC': ('pph22', 'pph23', 'pph26', 'pph42', 'pph15'),
}

# Tax object code of the slip when the recipient uses the PP 23 / PP 55 final rate (Coretax BPPU sample).
PP23_KOP = '28-423-01'

# Reference document types of the Coretax reference list (column "Kode Dokumen").
DOCUMENTS = [
    ('CommercialInvoice', 'Invoice (Surat Tagihan)'),
    ('TaxInvoice', 'Tax Invoice (Faktur Pajak)'),
    ('Contract', 'Contract (Kontrak)'),
    ('PaymentProof', 'Payment Proof (Bukti Pembayaran)'),
    ('Announcement', 'Announcement (Pengumuman)'),
    ('CurrentAccount', 'Current Account Service (Jasa Giro)'),
    ('Decree', 'Decree'),
    ('DeedOfEngagement', 'Deed of Engagement (Akta Perjanjian)'),
    ('DeedOfGeneral', 'Deed of General Meeting (Akta RUPS)'),
    ('StatementLetter', 'Statement Letter (Surat Pernyataan)'),
    ('TaxRegulationDoc', 'Tax Document (Dokumen Perpajakan)'),
    ('TradeConfirmation', 'Trade Confirmation'),
    ('OtherFacilityDoc', 'Other Facility Document'),
    ('Other', 'Other (Lainnya)'),
]


class OmL10nIdKop(models.Model):
    _name = 'om.l10n.id.kop'
    _description = 'Indonesian Tax Object Code (KOP)'
    _order = 'code'
    _rec_names_search = ['code', 'name']

    code = fields.Char(required=True, index=True, help="Tax object code (Kode Objek Pajak), e.g. 24-104-01.")
    name = fields.Char(string='Tax Object', required=True, translate=True)
    article = fields.Selection(ARTICLES, required=True, help="Income tax article the code belongs to.")
    rate = fields.Float(digits=(16, 4), help="Rate of the Coretax reference list, in percent.")
    deemed = fields.Float(
        string='Deemed Income %', digits=(16, 4), default=100.0,
        help="Part of the gross income the rate applies to (norma), in percent. 100 for most codes.")
    for_bppu = fields.Boolean(string='Residents (BPPU)', default=True)
    for_bpnr = fields.Boolean(string='Non-residents (BPNR)')
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint('unique(code)', 'A tax object code exists only once.')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for kop in self:
            kop.display_name = f"{kop.code} {kop.name}" if kop.code else kop.name

    @api.model
    def _om_find(self, code):
        return self.with_context(active_test=False).search([('code', '=', code)], limit=1)

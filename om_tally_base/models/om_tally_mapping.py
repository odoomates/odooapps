from odoo import fields, models


class OmTallyMapping(models.Model):
    """ The Odoo record made from (or linked to) a record of Tally. Keyed by the GUID of Tally per company, so
    importing again never makes a duplicate, and a record renamed in Tally is still found. """
    _name = 'om.tally.mapping'
    _description = 'Tally Mapping'
    _inherit = 'om.account.connector.mapping.mixin'
    _order = 'tally_type, tally_name'

    _connector_type_field = 'tally_type'
    _connector_key_field = 'tally_guid'
    _connector_name_field = 'tally_name'
    _connector_version_field = 'alter_id'

    import_id = fields.Many2one('om.tally.import', string='Tally Import', ondelete='set null', index=True)
    tally_type = fields.Selection([
        ('group', 'Group'),
        ('ledger', 'Ledger'),
        ('party', 'Party'),
        ('journal', 'Journal'),
        ('tax', 'Tax'),
        ('cost_category', 'Cost Category'),
        ('cost_centre', 'Cost Centre'),
        ('unit', 'Unit'),
        ('stock_group', 'Stock Group'),
        ('stock_category', 'Stock Category'),
        ('stock_item', 'Stock Item'),
        ('godown', 'Godown'),
        ('batch', 'Batch'),
        ('voucher', 'Voucher'),
        ('opening', 'Opening Entry'),
        ('opening_stock', 'Opening Stock'),
        ('bill', 'Bill'),
        ('uncleared', 'Uncleared Bank Entry'),
    ], required=True, index=True)
    tally_guid = fields.Char(string='Tally GUID', required=True, index=True)
    tally_name = fields.Char(string='Tally Name')
    alter_id = fields.Integer(string='Alter ID')
    _unique_guid = models.Constraint(
        'UNIQUE(company_id, tally_type, tally_guid, res_model)',
        "A record of Tally is mapped once per company.",
    )

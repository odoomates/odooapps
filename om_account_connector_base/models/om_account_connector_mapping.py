from odoo import api, fields, models


class OmAccountConnectorMappingMixin(models.AbstractModel):
    """ The Odoo record made from (or linked to) a record of the source, keyed by the ID of the source per company:
    importing again never makes a duplicate, and a record renamed in the source is still found.

    The model of the source adds import_id, the four fields named below and a unique constraint on the company, the
    type, the key and res_model. """
    _name = 'om.account.connector.mapping.mixin'
    _description = 'Accounting Connector Mapping'

    _connector_type_field = 'source_type'
    _connector_key_field = 'source_key'
    _connector_name_field = 'source_name'
    _connector_version_field = 'source_version'

    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    res_model = fields.Char(string='Odoo Model', required=True)
    res_id = fields.Many2oneReference(string='Odoo Record ID', model_field='res_model', required=True)
    record_ref = fields.Reference(selection='_selection_record_ref', string='Odoo Record',
                                  compute='_compute_record_ref')

    @api.model
    def _selection_record_ref(self):
        return [(model.model, model.name) for model in self.env['ir.model'].sudo().search([])]

    @api.depends('res_model', 'res_id')
    def _compute_record_ref(self):
        for mapping in self:
            record = mapping.res_model in self.env and self.env[mapping.res_model].browse(mapping.res_id).exists()
            mapping.record_ref = f'{mapping.res_model},{mapping.res_id}' if record else False

    @api.model
    def _connector_domain(self, company, source_type, keys, res_model):
        """ The mappings of one or more keys of the source. """
        return [('company_id', '=', company.id), (self._connector_type_field, '=', source_type),
                (self._connector_key_field, 'in', keys), ('res_model', '=', res_model)]

    @api.model
    def _connector_find(self, company, source_type, key, res_model):
        """ The Odoo record mapped to a key of the source, or an empty recordset. """
        if not key:
            return self.env[res_model]
        mapping = self.search(self._connector_domain(company, source_type, [key], res_model), limit=1)
        return self.env[res_model].browse(mapping.res_id).exists() if mapping else self.env[res_model]

    @api.model
    def _connector_set(self, import_record, source_type, key, record, name=None, version=0):
        """ Map a key of the source to an Odoo record (one record per key, model and company). """
        if not key or not record:
            return self
        record.ensure_one()
        company = import_record.company_id
        mapping = self.search(self._connector_domain(company, source_type, [key], record._name), limit=1)
        values = {'res_id': record.id, self._connector_name_field: name, self._connector_version_field: version,
                  'import_id': import_record.id}
        if mapping:
            mapping.write(values)
            return mapping
        return self.create({
            **values, 'company_id': company.id, self._connector_type_field: source_type,
            self._connector_key_field: key, 'res_model': record._name})

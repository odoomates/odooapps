from odoo import api, fields, models


class OmAccountConnectorStagingMixin(models.AbstractModel):
    """ A record read from the source, kept as the source sends it until the user imports it. The model of the source
    adds import_id and the two fields named below. """
    _name = 'om.account.connector.staging.mixin'
    _description = 'Accounting Connector Staging Record'
    _order = 'name'

    _connector_key_field = 'source_key'
    _connector_version_field = 'source_version'

    name = fields.Char(required=True, index=True)

    @api.model
    def _connector_stage_vals(self, values, allowed):
        """ The field values of a record read; a model with lines adds them here. """
        return {key: value for key, value in values.items() if key in allowed}

    @api.model
    def _connector_stage(self, import_record, records):
        """ Write the records read in place of the same ones read before: same key, or same name for those without a
        key. An older version of a record never replaces a newer one, and of a record sent twice the last one is
        kept. Returns how many were read. """
        Model = self.with_context(active_test=False)
        key_field, version_field = self._connector_key_field, self._connector_version_field
        existing = Model.search([('import_id', '=', import_record.id)])
        by_key = {record[key_field]: record for record in existing if record[key_field]}
        by_name = {record.name: record for record in existing}
        allowed = set(Model._fields) - {'id', 'import_id', 'company_id'}
        to_create = []
        for values in records:
            record = by_key.get(values.get(key_field)) or by_name.get(values['name'])
            if values.get('action') == 'delete':
                if isinstance(record, dict):
                    to_create.remove(record)
                    by_key.pop(record.get(key_field), None)
                    by_name.pop(record['name'], None)
                elif record:
                    record.unlink()
                    by_key.pop(values.get(key_field), None)
                    by_name.pop(values['name'], None)
                continue
            vals = self._connector_stage_vals(values, allowed)
            if record:
                version = values.get(version_field)
                known = record.get(version_field) if isinstance(record, dict) else record[version_field]
                if version and known and version < known:
                    continue
                if isinstance(record, dict):
                    record.update(vals)
                else:
                    record.write(vals)
            else:
                vals['import_id'] = import_record.id
                to_create.append(vals)
                by_name[values['name']] = vals
                if vals.get(key_field):
                    by_key[vals[key_field]] = vals
        if to_create:
            Model.create(to_create)
        return len(records)

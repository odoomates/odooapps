from odoo import api, fields, models, release


class DynamicReportHint(models.AbstractModel):
    _name = 'om.dynamic.report.hint'
    _description = 'Message on the Dynamic Version of a Report'

    # the apps that show the report on screen and a model of each, empty when the report is only printed
    _dynamic_report_modules = {'om_dynamic_reports': 'om.dynamic.report'}

    # a default and not a compute: the pop-up opens on a new record
    dynamic_report_url = fields.Char(
        string='Dynamic Report', readonly=True, default=lambda self: self._get_dynamic_report_url())

    @api.model
    def _get_missing_dynamic_module(self):
        return next((module for module, model in self._dynamic_report_modules.items()
                     if model not in self.env), False)

    @api.model
    def _get_dynamic_report_url(self):
        """The store page of the app that shows this report on screen: for the administrators who did not ignore
        the message, in a database where the app is not installed."""
        if not self.env.user.has_group('base.group_system'):
            return False
        module = self._get_missing_dynamic_module()
        if not module:
            return False
        ignored = self.env['ir.config_parameter'].sudo().get_str('om_dynamic_reports.hint_ignored.%s' % module)
        if str(self.env.uid) in (ignored or '').split(','):
            return False
        return 'https://apps.odoo.com/apps/modules/%s/%s' % (release.major_version, module)

    def action_open_dynamic_report(self):
        return {'type': 'ir.actions.act_url', 'url': self._get_dynamic_report_url(), 'target': 'new'}

    def action_ignore_dynamic_report(self):
        """Never show the message again to this user, in any report of the same app. The pop-up opens again with
        its values."""
        module = self._get_missing_dynamic_module()
        if module and self.env.user.has_group('base.group_system'):
            Parameter = self.env['ir.config_parameter'].sudo()
            key = 'om_dynamic_reports.hint_ignored.%s' % module
            users = {user for user in (Parameter.get_str(key) or '').split(',') if user} | {str(self.env.uid)}
            Parameter.set_str(key, ','.join(sorted(users, key=int)))
        self.dynamic_report_url = False
        action = self.env['ir.actions.act_window'].sudo().search(
            [('res_model', '=', self._name)], order='id', limit=1)
        return {
            'type': 'ir.actions.act_window',
            'name': self._get_dynamic_report_title() or action.name,
            'res_model': self._name,
            'res_id': self.id,
            'views': [(action.view_id.id, 'form')],
            'target': 'new',
        }

    def _get_dynamic_report_title(self):
        """The title of the pop-up, for the reports several menus open with the same form."""
        return False

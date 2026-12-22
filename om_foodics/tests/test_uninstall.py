from odoo.tests import TransactionCase, tagged

from odoo.addons.om_foodics import uninstall_hook


@tagged('post_install', '-at_install')
class TestFoodicsUninstall(TransactionCase):
    """ The app can be uninstalled once the switch is done: no Odoo record outside the app points to a
    model of the app, and the engine records of the app go with it. """

    def test_no_field_on_standard_models(self):
        fields_of_app = self.env['ir.model.data'].search([
            ('module', '=', 'om_foodics'), ('model', '=', 'ir.model.fields')]).mapped('res_id')
        # each module that extends a model also owns its id and display_name fields
        fields_ = self.env['ir.model.fields'].browse(fields_of_app).filtered(
            lambda f: f.name not in ('id', 'display_name'))
        self.assertFalse(fields_.filtered(lambda f: not f.model.startswith('om.foodics.')),
                         "the Foodics IDs live in the links only")
        pointing = self.env['ir.model.fields'].search([
            ('relation', '=like', 'om.foodics.%'), ('model', 'not like', 'om.foodics.%')])
        self.assertFalse(pointing, "no model of Odoo points to a model of the app")

    def test_uninstall_hook(self):
        backend = self.env['om.foodics.backend'].create({'name': 'X', 'access_token': 't'})
        job = backend._connector_enqueue('_connector_job_import_menu')
        syncs = self.env['om.connector.sync'].search([('backend_model', '=', 'om.foodics.backend')])
        self.assertTrue(syncs)
        mismatch = self.env['om.connector.mismatch']._connector_add(backend, 'other', 'check')
        uninstall_hook(self.env)
        self.assertFalse(job.exists())
        self.assertFalse(syncs.exists())
        self.assertFalse(mismatch.exists())

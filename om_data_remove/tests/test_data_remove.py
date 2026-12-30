from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

# The clearing deletes in the current transaction and never commits, so every test runs a real clearing and
# the test transaction rolls it back afterwards.

MASTER_MODELS = ['res.partner', 'res.company', 'res.users', 'res.currency', 'product.template', 'account.account',
                 'account.journal', 'account.tax', 'hr.employee', 'mrp.bom', 'project.project', 'stock.location',
                 'stock.warehouse', 'crm.team']


@tagged('post_install', '-at_install')
class TestDataRemove(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = new_test_user(cls.env, 'data_remove_admin', groups='base.group_system')
        cls.employee = new_test_user(cls.env, 'data_remove_employee', groups='base.group_user')

    def _run(self, name, records=None, user=None, **context):
        action = self.env.ref('om_data_remove.%s' % name).with_user(user or self.admin)
        if records:
            context.update(active_model=records._name, active_id=records[0].id, active_ids=records.ids)
        return action.with_context(**context).run()

    def _open(self):
        return self.env['x_om_data_remove'].with_user(self.admin).browse(self._run('action_open')['res_id'])

    def _count(self, table):
        self.env.cr.execute('SELECT count(*) FROM "%s"' % table)
        return self.env.cr.fetchone()[0]

    def _tables(self, cleaning):
        self._run('action_tables', cleaning)
        return self.env['x_om_data_remove_table'].search([('x_cleaning_id', '=', cleaning.id)])

    def _master_counts(self):
        return {name: self.env[name].with_context(active_test=False).search_count([])
                for name in MASTER_MODELS if name in self.env}

    # -- access ------------------------------------------------------------

    def test_only_the_administrators_can_use_it(self):
        cleaning = self._open()
        actions = self.env['ir.model.data'].search([
            ('module', '=', 'om_data_remove'), ('model', '=', 'ir.actions.server')])
        self.assertTrue(actions)
        for name in actions.mapped('name'):
            with self.assertRaises(AccessError, msg=name):
                self._run(name, cleaning, user=self.employee, om_models=['res.partner.category'])
        with self.assertRaises(AccessError):
            self.env['x_om_data_remove'].with_user(self.employee).create({'x_name': 'No'})

    def test_nothing_is_deleted_without_the_confirmation_word(self):
        cleaning = self._open()
        before = self._run('action_transactions')
        cleaning.x_confirmation = 'yes'
        for name in ('action_clear', 'action_delete_rows', 'action_delete'):
            with self.assertRaises(UserError):
                self._run(name, cleaning)
        self.assertEqual(self._run('action_transactions'), before)

    # -- clearing --------------------------------------------------------------

    def test_the_screen_counts_the_transactions(self):
        found = self._run('action_transactions') or []
        cleaning = self._open()
        self.assertEqual(cleaning.x_total, sum(count for _label, _name, count in found))
        for label, name, count in found:
            self.assertIn(label, cleaning.x_summary)
            self.assertEqual(count, self._count(self.env[name]._table))

    def test_clear_all_empties_the_transactions_and_keeps_the_master_data(self):
        partner = self.env['res.partner'].create({'name': 'Kept Partner'})
        has_mail = 'mail.message' in self.env
        if has_mail:
            partner.message_post(body='A note on a kept record')
        names = [name for _label, name, _count in self._run('action_transactions') or []]
        if not names:
            self.skipTest('no application with transactions is installed')
        masters = self._master_counts()
        cleaning = self._open()
        cleaning.x_confirmation = 'delete'
        action = self._run('action_clear', cleaning)
        after = self.env['x_om_data_remove'].browse(action['res_id'])
        self.assertNotIn('Not emptied', after.x_result)
        self.assertFalse(after.x_total)
        for name in names:
            self.assertEqual(self._count(self.env[name]._table), 0, name)
        self.assertEqual(self._master_counts(), masters)
        self.assertTrue(partner.exists())
        self.assertFalse(self.env['ir.attachment'].search_count([('res_model', 'in', names)]))
        self.assertFalse(self.env['ir.model.data'].search_count([('model', 'in', names)]))

    def test_the_numbering_starts_again(self):
        sequence = self.env['ir.sequence'].create({
            'name': 'Sales test', 'code': 'sale.order', 'prefix': 'TST', 'number_next': 42, 'padding': 3,
        })
        other = self.env['ir.sequence'].create({'name': 'Not cleared', 'code': 'om.not.cleared', 'number_next': 42})
        cleaning = self._open()
        cleaning.x_confirmation = 'DELETE'
        self._run('action_clear', cleaning)
        self.assertEqual(sequence.number_next_actual, 1)
        self.assertEqual(other.number_next_actual, 42)

    # -- the tables ------------------------------------------------------------

    def test_every_table_is_listed_and_the_framework_is_told_apart(self):
        lines = self._tables(self._open())
        self.env.cr.execute("SELECT count(*) FROM information_schema.tables "
                            "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'")
        self.assertEqual(len(lines), self.env.cr.fetchone()[0])
        for table in ('ir_model', 'ir_ui_view', 'ir_attachment', 'res_users', 'res_company', 'res_groups',
                      'res_currency', 'x_om_data_remove'):
            line = lines.filtered(lambda line, t=table: line.x_name == t)
            self.assertFalse(line.x_data or line.x_can_delete, table)
        partner = lines.filtered(lambda line: line.x_name == 'res_partner')
        self.assertEqual((partner.x_rows, partner.x_kind, partner.x_model),
                         (self._count('res_partner'), 'Kept records', 'res.partner'))
        with self.assertRaises(UserError):
            self._run('action_ask_tables', lines.filtered(lambda line: line.x_name == 'res_users'))

    def test_a_table_left_can_be_emptied(self):
        self.env['res.partner.category'].create({'name': 'Tag to delete'})
        cleaning = self._open()
        lines = self._tables(cleaning)
        self._run('action_ask_tables', lines.filtered(lambda line: line.x_name == 'res_partner_category'))
        self.assertEqual(cleaning.x_selected_count, self._count('res_partner_category'))
        cleaning.x_confirmation = 'DELETE'
        self._run('action_delete_rows', cleaning)
        self.assertEqual(self._count('res_partner_category'), 0)

    def test_a_table_kept_records_still_need_is_reported(self):
        # the partners of the users and of the companies cannot go: the database refuses the whole statement
        partners = self._count('res_partner')
        cleaning = self._open()
        self._run('action_ask_tables', self._tables(cleaning).filtered(lambda line: line.x_name == 'res_partner'))
        cleaning.x_confirmation = 'DELETE'
        self._run('action_delete_rows', cleaning)
        self.assertEqual(self._count('res_partner'), partners)
        line = self.env['x_om_data_remove_table'].search([
            ('x_cleaning_id', '=', cleaning.id), ('x_name', '=', 'res_partner')])
        self.assertTrue(line.x_error)

    def test_the_protected_tables_are_never_emptied(self):
        users = self._count('res_users')
        outcome = self._run('action_delete_tables', om_models=['res.users', 'ir.ui.view', 'res.currency'])
        self.assertEqual(outcome, {'deleted': {}, 'errors': {}})
        self.assertEqual(self._count('res_users'), users)

    # -- the records of an imported package --------------------------------------

    def test_the_records_of_a_package_are_reviewed_and_deleted(self):
        package = self.env['ir.module.module'].create({'name': 'om_test_pack', 'state': 'installed', 'imported': True})
        sample = self.env['res.partner'].create({'name': 'Sample'})
        used = self.env['res.partner'].create({'name': 'Used Sample'})
        self.env.company.partner_id.copy({'name': 'Not in the package'})
        self.env['res.users'].create({'name': 'User', 'login': 'om_pack_user', 'partner_id': used.id})
        self.env['ir.model.data'].create([
            {'module': 'om_test_pack', 'name': 'partner_%s' % partner.id, 'model': 'res.partner', 'res_id': partner.id}
            for partner in (sample, used)])
        cleaning = self._open()
        self.assertTrue(cleaning.x_has_packages)
        cleaning.x_module_id = package
        self._run('action_review', cleaning)
        lines = self.env['x_om_data_remove_record'].search([('x_cleaning_id', '=', cleaning.id)])
        self.assertEqual(lines.mapped('x_res_id'), [sample.id, used.id])
        self._run('action_ask_delete', lines)
        cleaning.x_confirmation = 'DELETE'
        self._run('action_delete', cleaning)
        self.assertFalse(sample.exists())
        self.assertTrue(used.exists())
        self.assertTrue(lines.exists().x_error)

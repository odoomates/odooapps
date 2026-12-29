# What a data rule opens beyond Odoo, and what it never opens.
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from .audit import has_access


@tagged('post_install', '-at_install')
class TestGrants(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.other_company = cls.env['res.company'].create({'name': 'Grants Other Company'})
        cls.branch = cls.env['res.company'].create({'name': 'Grants Branch', 'parent_id': cls.company.id})
        cls.user = new_test_user(cls.env, 'om_grants_user', groups='base.group_user', company_id=cls.company.id,
                                 company_ids=[(6, 0, cls.company.ids)])
        # no access from Odoo at all: each test gives what it needs. The company of a bank account is its contact's
        cls.model = cls.env['ir.model']._get('res.partner.bank')
        cls.env['ir.model.access'].search([('model_id', '=', cls.model.id)]).active = False
        cls.env['ir.rule'].search([('model_id', '=', cls.model.id)]).active = False
        cls.banks = {
            name: cls.env['res.partner.bank'].create({
                'acc_number': f'GRANT {name}',
                'partner_id': cls.env['res.partner'].create({
                    'name': f'Grants {name}', 'company_id': company.id if company else False}).id})
            for name, company in (('mine', cls.company), ('other', cls.other_company), ('branch', cls.branch),
                                  ('shared', None))}

    def _profile(self, **line):
        line = {'model_id': self.model.id, 'grant_confirmed': True,
                'domain': "[('acc_number', 'like', 'GRANT')]", **line}
        return self.env['om.access.profile'].create({
            'name': 'Grants', 'strictness': 'override', 'user_ids': [(6, 0, self.user.ids)],
            'model_ids': [(0, 0, line)]})

    def _seen(self, companies=None):
        Bank = self.env['res.partner.bank'].with_user(self.user)
        if companies:
            Bank = Bank.with_context(allowed_company_ids=companies.ids)
        found = Bank.search([('acc_number', 'like', 'GRANT')])
        return {name for name, bank in self.banks.items() if bank in found}

    def _odoo_gives(self, domain):
        """ The group of the user gives every right, on the records of ``domain``. """
        group = self.env.ref('base.group_user')
        self.env['ir.model.access'].create({
            'name': 'grants test', 'model_id': self.model.id, 'group_id': group.id,
            'perm_read': True, 'perm_write': True, 'perm_create': True, 'perm_unlink': True})
        self.env['ir.rule'].create({
            'name': 'grants test', 'model_id': self.model.id, 'groups': [(6, 0, group.ids)], 'domain_force': domain})

    def test_right_without_group_stays_in_the_companies(self):
        with self.assertRaises(AccessError):
            self._seen()
        self._profile(grant_read=True)
        self.assertEqual(self._seen(), {'mine', 'shared'})
        mine = self.banks['mine'].with_user(self.user)
        self.assertEqual(mine.acc_number, 'GRANT mine')
        with self.assertRaises(AccessError):
            mine.write({'acc_number': 'GRANT changed'})
        with self.assertRaises(AccessError):
            self.banks['other'].with_user(self.user).read(['acc_number'])

    def test_branches_only_when_allowed_on_the_user(self):
        profile = self._profile(grant_read=True)
        self.assertNotIn('branch', self._seen())
        self.user.company_ids += self.branch
        both = self.company + self.branch
        self.assertEqual(self._seen(both), {'mine', 'branch', 'shared'})
        profile.model_ids.write({'grant_company_scope': 'parent', 'grant_confirmed': True})
        self.assertEqual(self._seen(both), {'mine', 'shared'})

    def test_records_beyond_the_group_rules(self):
        self._odoo_gives("[('acc_number', '=', 'nothing')]")
        self.assertEqual(self._seen(), set())
        profile = self._profile()
        self.assertEqual(self._seen(), set(), "a rule without a grant only narrows")
        profile.model_ids.beyond_records = 'read'
        self.assertEqual(self._seen(), {'mine', 'shared'})
        mine = self.banks['mine'].with_user(self.user)
        self.assertFalse(has_access(mine, 'write'))
        with self.assertRaises(ValidationError):
            profile.model_ids.domain = False  # what was confirmed changes
        profile.model_ids.write({'beyond_records': 'write', 'grant_confirmed': True})
        self.assertTrue(has_access(mine, 'write'))

    def test_rules_of_everyone_and_restrictions_win(self):
        self._odoo_gives("[('acc_number', '=', 'nothing')]")
        self._profile(beyond_records='write')
        rule = self.env['ir.rule'].create({
            'name': 'grants everyone', 'model_id': self.model.id,
            'domain_force': "[('acc_number', '!=', 'GRANT mine')]"})
        self.assertEqual(self._seen(), {'shared'})
        rule.active = False
        self._profile(domain="[('acc_number', '=', 'GRANT mine')]", grant_confirmed=False)
        self.assertEqual(self._seen(), {'mine'})
        self._profile(perm_read=False, domain=False, grant_confirmed=False)
        with self.assertRaises(AccessError):
            self._seen()

    def test_create_right(self):
        self._profile(grant_read=True, grant_create=True)
        Bank = self.env['res.partner.bank'].with_user(self.user)
        self.assertTrue(Bank.create({'acc_number': 'GRANT new', 'partner_id': self.banks['mine'].partner_id.id}))
        with self.assertRaises(AccessError):
            Bank.create({'acc_number': 'GRANT new 2', 'partner_id': self.banks['other'].partner_id.id})

    def test_never_granted(self):
        with self.assertRaises(ValidationError):
            self._profile(grant_read=True, grant_confirmed=False)
        for name in ('res.users', 'ir.config_parameter', 'ir.attachment', 'mail.message', 'om.access.profile'):
            with self.subTest(model=name), self.assertRaises(ValidationError):
                self._profile(model_id=self.env['ir.model']._get_id(name), domain=False, grant_read=True)
        profile = self._profile(grant_read=True)
        portal = new_test_user(self.env, 'om_grants_portal', groups='base.group_portal')
        with self.assertRaises(ValidationError):
            profile.user_ids += portal
        with self.assertRaises(ValidationError):
            portal.access_profile_ids = profile
        with self.assertRaises(ValidationError):
            profile.assignment_ids = [(0, 0, {'user_id': portal.id})]
        with self.assertRaises(ValidationError):
            profile.group_ids = self.env.ref('base.group_portal')
        # an internal user turned into a portal one leaves the profile
        self.user.groups_id = self.env.ref('base.group_portal')
        self.assertFalse(self.user.access_profile_ids)
        self.assertNotIn(profile.group_id, self.user.groups_id)
        self.assertFalse(self.env['om.access.profile']._resolve(self.user.id).enabled)

    def test_warning_and_transfer(self):
        profile = self._profile(grant_read=True)
        self.assertTrue(profile.grants_more)
        self.assertIn('0 records without this, 2 with it', profile.model_ids.grant_warning)
        summary = self.env['om.access.test.user'].create({'user_id': self.user.id}).report
        self.assertIn('GRANTS MORE', summary)
        profile.name = 'Grants exported'
        copy = profile._om_import(profile._om_export())
        self.assertTrue(copy.model_ids.grant_read)
        self.assertEqual(profile.model_ids.copy_data()[0]['grant_read'], True)

    def test_menu_tree_and_setup_wizard(self):
        menu = self.env['ir.ui.menu'].create({
            'name': 'Grants Menu', 'action': 'ir.actions.act_window,%d' % self.env['ir.actions.act_window'].create({
                'name': 'Grants', 'res_model': 'res.partner.bank', 'view_mode': 'tree,form'}).id})
        profile = self._profile(domain=False, beyond_records='read')
        # closing the rule form from the panel saves nothing more: the rule restricts nothing, but gives
        panel = profile.om_menu_panel_set(menu.id, {'kind': 'data_rights'})
        self.assertTrue(panel['grants_more'])
        self.assertTrue(profile.model_ids.grants_more)
        self.assertTrue(profile.om_tree_state()['models']['res.partner.bank']['grants_more'])
        profile.model_ids.write({'domain': "[('acc_number', '=', 'GRANT mine')]", 'grant_confirmed': True})
        with self.assertRaises(ValidationError):
            profile.om_menu_panel_set(menu.id, {'kind': 'data_rights', 'records': 'all'})
        profile.om_set_read_only(menu.id, True)  # taking away asks nothing
        self.assertFalse(profile.model_ids.perm_write)

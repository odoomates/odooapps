from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from .common import PlmCommon


@tagged('post_install', '-at_install')
class TestChange(PlmCommon):

    def test_flow(self):
        change = self.make_change()
        proposal = change.new_bom_id
        self.assertFalse(proposal.active)
        self.assertEqual(proposal.om_revision_state, 'proposed')
        self.assertFalse(change.comparison)
        self.assertEqual(self.env['mrp.bom']._bom_find(self.table)[self.table], self.bom)
        with self.assertRaisesRegex(UserError, "the same as the revision in use"):
            change.action_submit()

        self.set_quantity(change, self.screw, 20)
        change.action_submit()
        self.assertEqual(change.approval_ids.user_ids, self.approver)
        self.assertEqual(change.activity_ids.user_id, self.approver)
        with self.assertRaises(AccessError):
            change.with_user(self.worker).action_agree()
        change.with_user(self.approver).action_agree()
        self.assertEqual(change.state, 'approved')
        self.assertFalse(change.activity_ids)

        change.action_put_in_use()
        new = change.new_bom_id.sudo()
        self.assertEqual((new.active, new.om_revision, new.om_revision_state), (True, 2, 'current'))
        self.assertEqual((self.bom.active, self.bom.om_revision, self.bom.om_revision_state), (False, 1, 'old'))
        self.assertEqual(self.env['mrp.bom']._bom_find(self.table)[self.table], new)
        self.assertEqual(self.line_of(self.bom, self.screw).product_qty, 16)
        self.assertIn('Rev. 2', new.display_name)
        with self.assertRaises(UserError):
            change.action_put_in_use()

    def test_copy_keeps_the_links(self):
        self.bom.allow_operation_dependencies = True
        cut, assemble = self.bom.operation_ids
        assemble.blocked_by_operation_ids = cut
        proposal = self.make_change().new_bom_id.sudo()
        self.assertEqual(self.line_of(proposal, self.top).operation_id, proposal.operation_ids[0])
        self.assertEqual(proposal.operation_ids[1].blocked_by_operation_ids, proposal.operation_ids[0])
        self.assertFalse(self.rows(self.bom, proposal))

    def test_approval_values_protected(self):
        """ Neither writing, importing, duplicating nor a default of the context gets round the approvals. """
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        for vals in (
            {'state': 'approved'}, {'approval_ids': [Command.clear()]}, {'contributor_ids': [Command.clear()]},
            {'submitted_snapshot': {}}, {'new_bom_id': self.bom.id}, {'base_bom_id': self.bom.id},
        ):
            with self.subTest(vals=vals), self.assertRaises(UserError):
                change.write(vals)
        with self.assertRaises(AccessError):
            self.make_change(state='approved')
        imported = self.env['om.mrp.change'].with_user(self.engineer).load(
            ['name', 'base_bom_id/.id', 'state'], [['Imported', str(self.bom.id), 'approved']])
        self.assertFalse(imported['ids'])
        with mute_logger('odoo.orm.models'), self.assertRaises(UserError):
            change.action_put_in_use()

        self.approve(change)
        self.assertEqual(change.copy().state, 'draft')
        self.assertFalse(change.copy().approval_ids)
        sneaky = self.env['om.mrp.change'].with_user(self.engineer).with_context(
            default_state='approved', default_submission=1).create({'name': 'x', 'base_bom_id': self.bom.id})
        self.assertEqual((sneaky.state, sneaky.submission), ('draft', 0))

        with self.assertRaises(AccessError):
            change.approval_ids.with_user(self.engineer).write({'state': 'agreed'})
        with self.assertRaises(AccessError):
            self.env['om.mrp.change.approval'].with_user(self.engineer).create({
                'change_id': change.id, 'name': 'x', 'state': 'agreed'})

    def test_bom_revision_protected(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        manager_proposal = change.new_bom_id.with_user(self.mrp_manager)
        with self.assertRaises(UserError):
            manager_proposal.active = True
        with self.assertRaises(UserError):
            manager_proposal.action_unarchive()
        with self.assertRaises(AccessError):
            manager_proposal.om_revision_state = 'current'
        with self.assertRaises(AccessError):
            self.env['mrp.bom'].with_user(self.mrp_manager).create({
                'product_tmpl_id': self.table.product_tmpl_id.id, 'om_revision_state': 'old'})
        # a plain engineer does not touch what is in use
        with self.assertRaises(AccessError):
            self.line_of(self.bom, self.screw).with_user(self.engineer).product_qty = 1
        with self.assertRaises(AccessError):
            self.bom.with_user(self.engineer).product_qty = 2
        with self.assertRaises(UserError):
            self.bom.unlink()

    def test_edit_after_approval(self):
        for edit in (
            lambda bom: setattr(self.line_of(bom, self.screw), 'product_qty', 24),
            lambda bom: bom.write({'bom_line_ids': [Command.create({'product_id': self.dust.id})]}),
            lambda bom: self.line_of(bom, self.leg).unlink(),
            lambda bom: setattr(bom.operation_ids[0], 'time_cycle_manual', 99),
            lambda bom: setattr(bom, 'product_qty', 3),
            lambda bom: bom.operation_ids[0].action_archive(),
        ):
            change = self.make_change()
            self.set_quantity(change, self.screw, 20)
            self.approve(change)
            edit(change.new_bom_id.with_user(self.engineer))
            self.assertEqual(change.state, 'draft')
            self.assertEqual(change.approval_ids.mapped('state'), ['pending'])
            with self.assertRaises(UserError):
                change.action_put_in_use()

    def test_date_after_approval(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        self.approve(change)
        change.effective_date = '2099-01-01'
        self.assertEqual(change.state, 'draft')

    def test_same_content_keeps_approval(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        self.approve(change)
        self.set_quantity(change, self.screw, 20)
        self.assertEqual(change.state, 'approved')

    def test_edit_behind_the_orm(self):
        """ An edit no method saw is found when the change is put in use. """
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        self.approve(change)
        self.env.flush_all()
        self.env.cr.execute("UPDATE mrp_bom_line SET product_qty = 99 WHERE id = %s",
                            self.line_of(change.new_bom_id, self.screw).ids)
        self.env.invalidate_all()
        with self.assertRaisesRegex(UserError, "not the one that was approved"):
            change.action_put_in_use()

    def test_stale_screen(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        change.action_submit()
        self.set_quantity(change, self.screw, 30)
        change.action_submit()
        with self.assertRaisesRegex(UserError, "since you opened it"):
            change.with_user(self.approver).with_context(om_submission=1).action_agree()
        change.with_user(self.approver).with_context(om_submission=2).action_agree()

    def test_author_cannot_approve(self):
        self.approver.group_ids += self.env.ref('om_mrp_plm.group_plm_user')
        other = self.mrp_manager
        self.rule.user_ids += other
        change = self.make_change()
        self.line_of(change.new_bom_id, self.screw).with_user(self.approver).product_qty = 20
        change.action_submit()
        self.assertEqual(change.activity_ids.user_id, other)
        with self.assertRaisesRegex(UserError, "somebody else"):
            change.with_user(self.approver).action_agree()
        change.with_user(other).action_agree()
        self.assertEqual(change.state, 'approved')

    def test_several_approvers(self):
        quality = self.env['om.mrp.change.approver'].create({
            'name': 'Quality', 'user_ids': [Command.set(self.mrp_manager.ids)]})
        category = self.env['product.category'].create({'name': 'Other things'})
        self.env['om.mrp.change.approver'].create({
            'name': 'Not for tables', 'user_ids': [Command.set(self.worker.ids)], 'categ_ids': category.ids})
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        change.action_submit()
        self.assertEqual(set(change.approval_ids.mapped('name')), {'Production', quality.name})
        change.with_user(self.approver).action_agree()
        self.assertEqual(change.state, 'review')
        with self.assertRaises(UserError):
            change.action_put_in_use()
        change.with_user(self.mrp_manager).action_agree()
        self.assertEqual(change.state, 'approved')

    def test_no_approver_set(self):
        """ Without a rule the administrators of the engineering changes decide, never nobody. """
        self.rule.active = False
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        change.action_submit()
        with self.assertRaises(AccessError):
            change.action_agree()
        change.with_user(self.env.ref('base.user_admin')).action_agree()
        self.assertEqual(change.state, 'approved')

    def test_refuse(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        change.action_submit()
        with self.assertRaises(AccessError):
            change.with_user(self.worker)._refuse('no')
        wizard = self.env['om.mrp.change.reason'].with_user(self.approver).create({
            'change_id': change.id, 'mode': 'refuse', 'reason': 'Too many screws'})
        wizard.action_confirm()
        self.assertEqual(change.state, 'draft')
        self.assertIn('Too many screws', change.refusal)
        change.action_submit()
        self.assertFalse(change.refusal)

    def test_direct_edit_detected(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        self.approve(change)
        self.line_of(self.bom, self.leg).with_user(self.mrp_manager).product_qty = 3
        change.invalidate_recordset()
        self.assertTrue(change.has_conflict)
        self.assertIn('Leg', change.conflict)
        with self.assertRaisesRegex(UserError, "was changed since"):
            change.action_put_in_use()
        self.assertEqual(self.line_of(self.bom, self.leg).product_qty, 3)

        change._keep_proposal('Four legs are needed')
        self.assertEqual(change.state, 'draft')
        self.assertFalse(change.has_conflict)
        self.assertIn('Four legs are needed', ''.join(change.message_ids.mapped('body')))
        new = self.apply(change)
        self.assertEqual(self.line_of(new, self.leg).product_qty, 4)

    def test_two_changes(self):
        first, second = self.make_change(), self.make_change()
        self.assertEqual(first.other_change_ids, second)
        self.set_quantity(first, self.screw, 20)
        self.set_quantity(second, self.leg, 5)
        self.approve(second)
        self.apply(first)
        second.invalidate_recordset()
        self.assertTrue(second.has_conflict)
        with self.assertRaises(UserError):
            second.action_put_in_use()

        second.action_start_again()
        self.assertEqual(second.base_bom_id, first.new_bom_id)
        self.assertEqual(self.line_of(second.new_bom_id, self.screw).product_qty, 20)
        self.assertEqual(self.line_of(second.new_bom_id, self.leg).product_qty, 4)
        self.set_quantity(second, self.leg, 5)
        new = self.apply(second)
        self.assertEqual(new.om_revision, 3)
        family = self.env['mrp.bom'].with_context(active_test=False).search([
            ('product_tmpl_id', '=', self.table.product_tmpl_id.id)])
        self.assertEqual(family.filtered('active'), new)

    def test_archived_in_the_meantime(self):
        change = self.make_change()
        self.set_quantity(change, self.screw, 20)
        self.approve(change)
        self.bom.action_archive()
        with self.assertRaises(UserError):
            change.action_put_in_use()

    def test_bring_back(self):
        self.make_revision()
        with self.assertRaises(UserError):
            self.bom.action_unarchive()
        action = self.bom.with_user(self.engineer).action_om_bring_back()
        change = self.env['om.mrp.change'].with_user(self.engineer).browse(action['res_id'])
        new = self.apply(change)
        self.assertEqual(new.om_revision, 3)
        self.assertEqual(self.line_of(new, self.screw).product_qty, 16)
        self.assertFalse(self.rows(self.bom, new))
        self.assertEqual(self.bom.om_revision_state, 'old')

    def test_old_revision_read_only(self):
        self.make_revision()
        bom = self.bom.with_user(self.mrp_manager)
        for edit in (
            lambda: bom.write({'product_qty': 2}),
            lambda: self.line_of(bom, self.screw).write({'product_qty': 2}),
            lambda: self.line_of(bom, self.screw).unlink(),
            lambda: bom.operation_ids[0].action_archive(),
            lambda: bom.byproduct_ids.write({'cost_share': 1}),
            lambda: self.env['mrp.bom.line'].with_user(self.mrp_manager).create({
                'bom_id': bom.id, 'product_id': self.dust.id}),
        ):
            with self.assertRaisesRegex(UserError, "earlier revision"):
                edit()
        with self.assertRaises(UserError):
            bom.unlink()

    def test_product_archived_and_back(self):
        """ Community writes on every BoM of the product: only the revision in use comes back. """
        new = self.make_revision()
        change = self.make_change(new)
        self.table.product_tmpl_id.action_archive()
        self.assertFalse(new.active)
        self.table.product_tmpl_id.action_unarchive()
        self.assertTrue(new.active)
        self.assertFalse(self.bom.active)
        self.assertFalse(change.new_bom_id.active)

    def test_unit_of_the_product(self):
        new = self.make_revision()
        other_unit = self.env['uom.uom'].create({'name': 'Piece'})
        self.screw.product_tmpl_id.with_user(self.env.ref('base.user_admin'))._update_uom(other_unit.id) \
            if hasattr(self.screw.product_tmpl_id, '_update_uom') else self.screw._update_uom(other_unit.id)
        self.assertEqual(self.line_of(new, self.screw).uom_id, other_unit)
        self.assertEqual(self.line_of(self.bom, self.screw).uom_id, other_unit)

    def test_change_control(self):
        with self.assertRaises(AccessError):
            self.bom.with_user(self.mrp_manager).om_change_control = True
        self.bom.with_user(self.env.ref('base.user_admin')).om_change_control = True
        with self.assertRaisesRegex(UserError, "under change control"):
            self.line_of(self.bom, self.screw).with_user(self.mrp_manager).product_qty = 1
        new = self.make_revision()
        self.assertTrue(new.om_change_control)

    def test_cancel_and_delete(self):
        change = self.make_change()
        proposal = change.new_bom_id
        self.set_quantity(change, self.screw, 20)
        change.action_submit()
        with self.assertRaises(UserError):
            change.unlink()
        change.action_cancel()
        self.assertFalse(change.activity_ids)
        with self.assertRaises(UserError):
            self.set_quantity(change, self.screw, 21)
        change.action_back_to_draft()
        self.set_quantity(change, self.screw, 21)
        change.action_cancel()
        change.unlink()
        self.assertFalse(proposal.exists())
        self.bom.unlink()

    def test_fixed_fields(self):
        proposal = self.make_change().new_bom_id
        with self.assertRaisesRegex(UserError, "same in every revision"):
            proposal.with_user(self.engineer).product_tmpl_id = self.top.product_tmpl_id

    def test_companies(self):
        company = self.env['res.company'].create({'name': 'Second', 'tz': 'Asia/Tokyo'})
        self.env.user.company_ids += company
        bom = self.make_bom(self.top, [(self.screw, 1)], company_id=company.id)
        change = self.env['om.mrp.change'].create({'name': 'There', 'base_bom_id': bom.id})
        self.assertEqual((change.company_id, change.tz_company_id), (company, company))
        self.assertFalse(self.env['om.mrp.change'].with_user(self.engineer).search([('id', '=', change.id)]))
        with self.assertRaises(AccessError):
            self.make_change(bom)
        # an approver without access to the company is not asked
        self.line_of(change.new_bom_id, self.screw).product_qty = 2
        with self.assertRaisesRegex(UserError, "Nobody can give"):
            change.action_submit()

    def test_shared_bom(self):
        (self.saw + self.bench).company_id = False
        self.bom.company_id = False
        new = self.make_revision()
        self.assertFalse(new.company_id)
        company = self.env['res.company'].create({'name': 'Second'})
        self.assertEqual(self.env['mrp.bom']._bom_find(self.table, company_id=company.id)[self.table], new)

    def test_form(self):
        with Form(self.env['om.mrp.change'].with_user(self.engineer)) as form:
            form.name = 'From the form'
            form.base_bom_id = self.bom
        change = form.record
        self.assertTrue(change.new_bom_id)
        with Form(change.new_bom_id.with_user(self.engineer), view='mrp.mrp_bom_form_view') as form:
            with form.bom_line_ids.edit(0) as line:
                line.product_qty = 7
        self.assertTrue(change.comparison)

    def test_approver_needs_access(self):
        user = self.env['res.users'].create({
            'name': 'Nobody', 'login': 'plm_nobody', 'group_ids': [Command.set(self.env.ref('base.group_user').ids)]})
        with self.assertRaises(ValidationError):
            self.rule.user_ids += user

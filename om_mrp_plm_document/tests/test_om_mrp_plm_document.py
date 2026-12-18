from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.om_mrp_plm.tests.common import PlmCommon


@tagged('post_install', '-at_install')
class TestMrpPlmDocument(PlmCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        documents_user = cls.env.ref('om_document.group_documents_user')
        for user in cls.engineer + cls.approver + cls.worker + cls.mrp_manager:
            user.group_ids += documents_user
        cls.drawing = cls.add_drawing(cls.bom, 'table.pdf', b'first drawing')

    @classmethod
    def add_drawing(cls, bom, name, content):
        return cls.env['om.documents.document'].with_user(bom.env.uid).create({
            'name': name, 'file_name': name, 'datas': BinaryBytes(content),
            'folder_id': bom._get_documents_folder().id, 'res_model': 'mrp.bom', 'res_id': bom.id})

    def test_flow(self):
        change = self.make_change()
        proposal = change.new_bom_id
        copy = proposal._om_plm_drawings()
        self.assertEqual((copy.name, copy._get_raw()), ('table.pdf', b'first drawing'))
        self.assertNotEqual(copy.attachment_id, self.drawing.attachment_id)
        self.assertEqual(copy.folder_id, self.drawing.folder_id)
        self.assertFalse(self.rows(self.bom, proposal.sudo()))

        # a drawing alone is a change
        copy.with_user(self.engineer).datas = BinaryBytes(b'second drawing')
        self.add_drawing(proposal.with_user(self.engineer), 'detail.pdf', b'detail')
        rows = self.rows(self.bom, proposal.sudo())
        self.assertIn(('table.pdf', 'File'), rows)
        self.assertIn(('detail.pdf', 'added'), rows)
        self.assertEqual(self.drawing._get_raw(), b'first drawing')
        order = self.make_order(confirm=True)
        new = self.apply(change)
        self.assertEqual(order.bom_id._om_plm_drawings(), self.drawing)
        self.assertEqual(new._om_plm_drawings().mapped('name'), ['table.pdf', 'detail.pdf'])
        self.assertEqual(order.om_drawing_count, 1)
        action = order.with_user(self.worker).action_om_drawings()
        self.assertEqual(
            self.env['om.documents.document'].with_user(self.worker).search(action['domain']), self.drawing)

    def test_edit_after_approval(self):
        for index, edit in enumerate((
            lambda document: document.write({'datas': BinaryBytes(b'other')}),
            lambda document: document.write({'name': 'other.pdf'}),
            lambda document: document.action_archive(),
            lambda document: document.unlink(),
            lambda document: self.add_drawing(change.new_bom_id, 'more.pdf', b'more'),
        )):
            change = self.make_change()
            self.set_quantity(change, self.screw, 20)
            self.approve(change)
            edit(change.new_bom_id._om_plm_drawings().with_user(self.engineer))
            self.assertEqual(change.state, 'draft', index)

    def test_who_edits(self):
        """ The drawings in use are edited like the bill of materials in use. """
        with self.assertRaises(AccessError):
            self.drawing.with_user(self.engineer).datas = BinaryBytes(b'sneaky')
        with self.assertRaises(AccessError):
            self.add_drawing(self.bom.with_user(self.engineer), 'sneaky.pdf', b'sneaky')
        change = self.make_change()
        self.drawing.with_user(self.mrp_manager).datas = BinaryBytes(b'direct')
        change.invalidate_recordset()
        self.assertTrue(change.has_conflict)
        self.assertIn('table.pdf', change.conflict)

    def test_old_revision(self):
        self.make_revision()
        for user in (self.mrp_manager, self.env.ref('base.user_admin')):
            drawing = self.drawing.with_user(user)
            for edit in (
                lambda drawing=drawing: drawing.write({'datas': BinaryBytes(b'x')}),
                lambda drawing=drawing: drawing.write({'res_id': False, 'res_model': False}),
                lambda drawing=drawing: drawing.unlink(),
            ):
                with self.assertRaises(UserError):
                    edit()
        with self.assertRaises(UserError):
            self.drawing.sudo().datas = BinaryBytes(b'x')
        # a file in the discussion is still possible
        self.env['ir.attachment'].create({
            'name': 'note.txt', 'raw': b'note', 'res_model': 'mrp.bom', 'res_id': self.bom.id})
        self.assertEqual(self.bom._om_plm_drawings(), self.drawing)

    def test_change_deleted(self):
        change = self.make_change()
        drawings = change.new_bom_id._om_plm_drawings()
        change.unlink()
        self.assertFalse(drawings.exists())
        self.assertTrue(self.drawing.exists())

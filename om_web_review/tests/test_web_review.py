from lxml import etree

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestWebReview(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env['res.partner.category']
        cls.categories = cls.Category.create([{'name': f'Review {index}', 'color': 1} for index in range(3)])
        cls.view = cls.env['ir.ui.view'].create({
            'name': 'res.partner.category.review.test',
            'model': 'res.partner.category',
            'type': 'review',
            'arch': """
                <review title="name" done_domain="[('color', '=', 11)]">
                    <field name="parent_id"/>
                    <field name="color" editable="1"/>
                    <button name="action_archive" type="object" string="Archive" hotkey="a"/>
                    <button name="action_unarchive" type="object" string="Restore" hotkey="u" access="read"/>
                </review>
            """,
        })
        cls.domain = [('id', 'in', cls.categories.ids)]
        cls.reader = new_test_user(cls.env, login='om_review_reader', groups='base.group_user')

    def _make_view(self, body, attributes=''):
        return self.env['ir.ui.view'].create({
            'name': 'res.partner.category.review.bad',
            'model': 'res.partner.category',
            'type': 'review',
            'arch': f'<review {attributes}>{body}</review>',
        })

    def _pile(self, model=None, res_ids=None):
        model = model or self.Category
        return model.web_review_pile(self.domain, 'id', self.view.id, res_ids)

    # -------------------------------------------------------------------------
    # Arch validation
    # -------------------------------------------------------------------------

    def test_hotkey_given_twice(self):
        with self.assertRaisesRegex(ValidationError, 'given to two buttons'):
            self._make_view("""
                <button name="action_archive" type="object" string="Archive" hotkey="a"/>
                <button name="action_unarchive" type="object" string="Restore" hotkey="a"/>
            """)

    def test_hotkey_of_the_view(self):
        for key in ('j', 'k', 'e', 'z'):
            with self.subTest(key=key), self.assertRaisesRegex(ValidationError, 'used by the review view'):
                self._make_view(f'<button name="action_archive" type="object" string="Archive" hotkey="{key}"/>')
        with self.assertRaisesRegex(ValidationError, 'one lowercase letter or digit'):
            self._make_view('<button name="action_archive" type="object" string="Archive" hotkey="ctrl+a"/>')

    def test_unknown_button(self):
        with self.assertRaisesRegex(ValidationError, 'not a valid action'):
            self._make_view('<button name="action_does_not_exist" type="object" string="Nothing"/>')
        with self.assertRaisesRegex(ValidationError, 'type object or action'):
            self._make_view('<button special="cancel" string="Close"/>')

    def test_invalid_attributes(self):
        with self.assertRaisesRegex(ValidationError, 'Attribute title'):
            self._make_view('', 'title="child_ids"')
        with self.assertRaisesRegex(ValidationError, 'done_domain'):
            self._make_view('', """done_domain="[('no_such_field', '=', 1)]\"""")
        with self.assertRaisesRegex(ValidationError, 'lines of child_ids'):
            self._make_view('<field name="child_ids"/>')
        with self.assertRaisesRegex(ValidationError, 'Attribute access'):
            self._make_view('<button name="action_archive" type="object" string="Archive" access="all"/>')

    # -------------------------------------------------------------------------
    # Pile
    # -------------------------------------------------------------------------

    def test_pile_order_and_done_domain(self):
        self.assertEqual(self._pile(), self.categories.ids)
        self.categories[1].color = 11
        self.assertEqual(self._pile(), (self.categories[0] | self.categories[2]).ids,
                         "a record matching done_domain is not in the pile")
        reversed_ids = self.categories.ids[::-1]
        self.assertEqual(self._pile(res_ids=reversed_ids), [reversed_ids[0], reversed_ids[2]],
                         "the records given keep their order")

    def test_record_leaves_pile_after_button(self):
        category = self.categories[0]
        self.assertEqual(self._pile(res_ids=category.ids), category.ids)
        category.action_archive()
        self.assertEqual(self._pile(res_ids=category.ids), [],
                         "the record no longer matches the search after its button")

    # -------------------------------------------------------------------------
    # Access
    # -------------------------------------------------------------------------

    def test_write_buttons_disabled_without_write_access(self):
        Category = self.Category.with_user(self.reader)
        self.assertFalse(Category.has_access('write'))
        arch = etree.fromstring(Category.get_view(self.view.id, 'review')['arch'])
        buttons = {button.get('name'): button for button in arch.iter('button')}
        self.assertEqual(buttons['action_archive'].get('disabled'), '1')
        self.assertIsNone(buttons['action_unarchive'].get('disabled'), "a button reading only stays enabled")
        # who may write gets the buttons enabled
        arch = etree.fromstring(self.Category.get_view(self.view.id, 'review')['arch'])
        self.assertFalse([button for button in arch.iter('button') if button.get('disabled')])

    def test_pile_with_access_of_the_user(self):
        Category = self.Category.with_user(self.reader)
        self.assertEqual(self._pile(Category), self.categories.ids, "who may read reviews the records")
        with self.assertRaises(AccessError):
            Category.browse(self.categories[0].id).action_archive()
        self.assertEqual(self._pile(Category, self.categories[:1].ids), self.categories[:1].ids,
                         "the record refused stays in the pile")

    def test_attachment(self):
        category = self.categories[0]
        self.assertFalse(category.web_review_attachment())
        self.env['ir.attachment'].create({
            'name': 'notes.txt', 'raw': b'notes', 'res_model': category._name, 'res_id': category.id,
        })
        self.assertFalse(category.web_review_attachment(), "only a PDF or an image is previewed")
        scan = self.env['ir.attachment'].create({
            'name': 'scan.pdf', 'raw': b'%PDF-1.4 scan', 'mimetype': 'application/pdf',
            'res_model': category._name, 'res_id': category.id,
        })
        self.assertEqual(category.web_review_attachment()['id'], scan.id)

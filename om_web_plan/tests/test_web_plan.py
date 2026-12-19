from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import BinaryBytes

PNG = bytes.fromhex(
    '89504e470d0a1a0a0000000d4948445200000001000000010806000000'
    '1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082')


@tagged('post_install', '-at_install')
class TestWebPlan(TransactionCase):

    def test_plan_model_needs_positions(self):
        # contacts have no floor plan position
        with self.assertRaisesRegex(ValidationError, 'cannot be placed on a floor plan'):
            self.env['om.web.plan'].create({'name': 'Office', 'res_model': 'res.partner'})
        with self.assertRaisesRegex(ValidationError, 'does not exist'):
            self.env['om.web.plan'].create({'name': 'Office', 'res_model': 'no.such.model'})

    def test_plan_view_needs_positions(self):
        with self.assertRaisesRegex(ValidationError, 'cannot be placed on a floor plan'):
            self.env['ir.ui.view'].create({
                'name': 'test plan view',
                'model': 'res.partner',
                'type': 'plan',
                'arch': '<plan color="type"><field name="email"/></plan>',
            })

    def test_background_must_be_image(self):
        plans = self.env['om.web.plan']
        model = next((name for name in self.env if not self.env[name]._abstract
                      and not plans._plan_model_error(name)), None)
        if not model:
            self.skipTest("no model with floor plan positions installed")
        plan = plans.create({'name': 'Hall', 'res_model': model, 'image': BinaryBytes(PNG)})
        self.assertTrue(plan._plan_image_data_url().startswith('data:image/png;base64,'))
        with self.assertRaisesRegex(ValidationError, 'must be a PNG'):
            plan.image = BinaryBytes(b'just some text')

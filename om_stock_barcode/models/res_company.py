from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_barcode_sound = fields.Boolean(
        string="Barcode Sounds", default=True,
        help="Play a sound and vibrate on each scan in the Barcode app.")
    om_barcode_camera = fields.Boolean(
        string="Barcode Camera", default=True,
        help="Show the camera button in the Barcode app, to scan with the camera of a phone or tablet.")
    om_barcode_count_blind = fields.Boolean(
        string="Blind Count",
        help="The count screen of the Barcode app does not show the recorded quantity. Users who approve counts "
             "see it in the review.")
    om_barcode_count_recount = fields.Boolean(
        string="Count Large Differences Again",
        help="A line too far from the recorded quantity must be counted a second time in the Barcode app before it "
             "is applied.")
    om_barcode_count_tolerance = fields.Float(
        string="Count Tolerance", default=5.0,
        help="Difference accepted without a second count, as a percentage of the recorded quantity.")
    om_barcode_count_approval = fields.Boolean(
        string="Counts Need Approval",
        help="Only the users allowed to approve inventory counts can apply them, in the Barcode app and in the "
             "Inventory app. The others send their counts for approval.")

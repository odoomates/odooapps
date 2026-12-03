import re

from odoo import models

# Odoo's carriers write the numbers of several parcels in one reference, separated by commas
TRACKING_SEPARATORS = re.compile(r'[,;\n]+')
# fields that other modules may add to the packages for the tracking number of each parcel
PACKAGE_TRACKING_FIELDS = ('carrier_tracking_ref', 'tracking_number', 'tracking_ref')


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _connector_tracking_numbers(self):
        """ The tracking numbers of this delivery, in their order, each once: the numbers of its tracking
        reference (several parcels give several numbers, separated by commas), then those of its
        packages when a module adds a tracking number to them. """
        self.ensure_one()
        numbers = []
        reference = self['carrier_tracking_ref'] if 'carrier_tracking_ref' in self._fields else False
        for number in TRACKING_SEPARATORS.split(reference or ''):
            numbers.append(number.strip())
        packages = self.move_line_ids.result_package_id
        field = next((f for f in PACKAGE_TRACKING_FIELDS if f in packages._fields), None)
        if field:
            numbers += [(package[field] or '').strip() for package in packages]
        return list(dict.fromkeys(number for number in numbers if number))

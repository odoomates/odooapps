import logging

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

_logger = logging.getLogger(__name__)

# contacts located at once by "Locate them", more are queued for the scheduled action
LOCATE_NOW_LIMIT = 3
DEFAULT_BATCH_SIZE = 10
# seconds a cron run needs left to locate one more address
MIN_TIME_LEFT = 40


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_map_geocode_state = fields.Selection(
        [('queued', "Waiting"), ('failed', "Not Found")], string="Map Location", copy=False,
        help="Waiting: the address is located in the background for the map view. "
             "Not Found: the geocoding service found no place for the address.")

    def _om_map_is_located(self):
        self.ensure_one()
        return bool(self.partner_latitude or self.partner_longitude)

    def _om_map_has_address(self):
        self.ensure_one()
        return bool(self.street or self.zip or self.city or self.country_id)

    def _om_map_locate(self):
        """ Locate the contacts without coordinates: at once when they are a few, else queue them for
        the scheduled action that respects the rate limit of the geocoding service.

        :return: dict with ``located`` (count), ``failed`` (names) and ``queued`` (count)
        """
        partners = self._filtered_access('write').filtered(lambda partner: not partner._om_map_is_located())
        if len(partners) <= LOCATE_NOW_LIMIT:
            failed = partners._om_map_geocode()
            return {'located': len(partners - failed), 'failed': failed.mapped('display_name'), 'queued': 0}
        partners.write({'om_map_geocode_state': 'queued'})
        self.env.ref('om_web_map.ir_cron_map_geocode')._trigger()
        return {'located': 0, 'failed': [], 'queued': len(partners)}

    def _om_map_geocode(self):
        """ Locate the contacts with the geocoding service set in Settings.

        :return: the contacts not found (marked as such)
        """
        failed = self.browse()
        for partner in self.with_context(lang='en_US'):
            result = None
            if partner._om_map_has_address():
                result = partner._geo_localize(
                    partner.street, partner.zip, partner.city, partner.state_id.name, partner.country_id.name)
            if result:
                partner.write({
                    'partner_latitude': result[0],
                    'partner_longitude': result[1],
                    'date_localization': fields.Date.context_today(partner),
                    'should_be_geolocalized': False,
                    'om_map_geocode_state': False,
                })
            else:
                partner.om_map_geocode_state = 'failed'
                failed |= partner
        return failed

    @api.model
    def _om_map_queue_domain(self):
        return (
            Domain('om_map_geocode_state', '=', 'queued')
            & (Domain('partner_latitude', '=', False) | Domain('partner_latitude', '=', 0))
            & (Domain('partner_longitude', '=', False) | Domain('partner_longitude', '=', 0))
        )

    @api.model
    def _om_map_cron_geocode(self, batch_size=None):
        """ Locate the queued contacts, ``batch_size`` per run (Settings, default 10). The geocoding
        service is called one address at a time and waits between calls. """
        if not batch_size:
            batch_size = self.env['ir.config_parameter'].sudo().get_int(
                'om_web_map.geocode_batch_size') or DEFAULT_BATCH_SIZE
        # queued contacts located meanwhile (by hand or by another module) leave the queue
        self.search(Domain('om_map_geocode_state', '=', 'queued') & ~self._om_map_queue_domain()).write(
            {'om_map_geocode_state': False})
        domain = self._om_map_queue_domain()
        partners = self.search(domain, limit=batch_size, order='id')
        remaining = len(partners) if len(partners) < batch_size else self.search_count(domain)
        self.env['ir.cron']._commit_progress(remaining=remaining)
        for partner in partners:
            try:
                partner._om_map_geocode()
            except UserError as error:
                _logger.warning("Map: contact %s could not be located: %s", partner.id, error)
                partner.om_map_geocode_state = 'failed'
            # the geocoding service waits between calls: leave the rest to the next run in time
            if self.env['ir.cron']._commit_progress(1) < MIN_TIME_LEFT:
                break

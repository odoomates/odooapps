import logging

import requests

from odoo import api, models
from odoo.exceptions import UserError
from odoo.fields import Domain

_logger = logging.getLogger(__name__)

DEFAULT_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
DEFAULT_TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
# most routing servers refuse longer routes in one request
MAX_ROUTE_POINTS = 100
ROUTE_TIMEOUT = 10


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _get_view_fields(self, view_type, models):
        if view_type == 'map':
            # popup fields, ordering and group by can use any field of the model
            models[self._name] = list(self._fields.keys())
            return models
        return super()._get_view_fields(view_type, models)

    @api.model
    def _map_partner_path(self, partner_field):
        """ Path from the records of the view to their contact, '' when the records are contacts. """
        if partner_field == 'id' and self._name == 'res.partner':
            return ''
        field = self._fields.get(partner_field)
        if not field or field.type != 'many2one' or field.comodel_name != 'res.partner':
            raise UserError(self.env._("Field %s is not a contact of the records.", partner_field))
        return partner_field

    @api.model
    def _map_unlocated_domain(self, partner_field, with_partner=True):
        """ Domain of the records whose contact has no coordinates.

        :param bool with_partner: only the records that have a contact (the others cannot be located)
        """
        path = self._map_partner_path(partner_field)
        prefix = f'{path}.' if path else ''
        unlocated = (
            (Domain(f'{prefix}partner_latitude', '=', False) | Domain(f'{prefix}partner_latitude', '=', 0))
            & (Domain(f'{prefix}partner_longitude', '=', False) | Domain(f'{prefix}partner_longitude', '=', 0))
        )
        if not path:
            return unlocated
        if with_partner:
            return Domain(path, '!=', False) & unlocated
        return Domain(path, '=', False) | unlocated

    def _map_partners(self, partner_field):
        """ Contacts of the records, one per record (empty recordset when none). """
        path = self._map_partner_path(partner_field)
        if not path:
            return {record.id: record for record in self}
        return {record.id: record[path] for record in self}

    @api.model
    def _map_settings(self):
        params = self.env['ir.config_parameter'].sudo()
        return {
            'tile_url': params.get_str('om_web_map.tile_url') or DEFAULT_TILE_URL,
            'tile_attribution': params.get_str('om_web_map.tile_attribution') or DEFAULT_TILE_ATTRIBUTION,
            'road_routing': bool(params.get_str('om_web_map.osrm_url').strip()),
        }

    @api.model
    def get_map_data(self, domain, partner_field, read_specification, groupby=None, order=None,
                     limit=None, offset=0):
        """ Return the records shown by a map view and the places of their contacts.

        :param domain: search domain
        :param str partner_field: many2one to contacts giving the place of a record
            (``id`` when the records are contacts)
        :param read_specification: web_read specification of the records
        :param list groupby: groupby specifications, the first one gives the colour of the pins
        :param str order: order of the records, also the visit order of a route
        :param int limit: maximum number of records
        :param int offset: number of records to skip
        :return: dict with ``records``, ``length``, ``places`` (by record id), ``groups``,
            ``unlocated`` (counters on the whole search) and ``settings``
        """
        domain = Domain(domain)
        records = self.search(domain, order=order, limit=limit, offset=offset)
        length = offset + len(records)
        if limit and len(records) >= limit:
            length = self.search_count(domain)

        places = {}
        partners_by_record = records._map_partners(partner_field)
        all_partners = self.env['res.partner'].union(*partners_by_record.values())
        readable = all_partners._filtered_access('read')
        for record_id, partner in partners_by_record.items():
            if not partner or partner not in readable:
                continue
            if not (partner.partner_latitude or partner.partner_longitude):
                places[record_id] = {'partner_id': partner.id, 'located': False}
                continue
            places[record_id] = {
                'partner_id': partner.id,
                'located': True,
                'lat': partner.partner_latitude,
                'lng': partner.partner_longitude,
                'name': partner.display_name,
                'address': ', '.join(line.strip() for line in (partner.contact_address or '').splitlines()
                                     if line.strip()),
            }

        groups = []
        groupby = [spec for spec in (groupby or []) if spec.split(':')[0] in self._fields]
        if groupby and records:
            groups = [
                {'value': group[groupby[0]], 'ids': group['id:array_agg']}
                for group in self.formatted_read_group(
                    Domain('id', 'in', records.ids), groupby[:1], ['id:array_agg'])
            ]

        path = self._map_partner_path(partner_field)
        state_field = f'{path}.om_map_geocode_state' if path else 'om_map_geocode_state'
        locatable = domain & self._map_unlocated_domain(partner_field)
        return {
            'records': records.web_read(read_specification),
            'length': length,
            'places': places,
            'groups': groups,
            'unlocated': {
                'count': self.search_count(domain & self._map_unlocated_domain(partner_field, with_partner=False)),
                'locatable': self.search_count(locatable),
                'queued': self.search_count(locatable & Domain(state_field, '=', 'queued')),
                'failed': self.search_count(locatable & Domain(state_field, '=', 'failed')),
            },
            'settings': self._map_settings(),
        }

    @api.model
    def map_locate(self, domain, partner_field):
        """ Locate the contacts without coordinates of the records matching ``domain``: at once when
        they are a few, else in the background by the scheduled action.

        :return: dict with ``located`` (count), ``failed`` (names) and ``queued`` (count)
        """
        records = self.search(Domain(domain) & self._map_unlocated_domain(partner_field))
        partners = self.env['res.partner'].union(*records._map_partners(partner_field).values())
        return partners._om_map_locate()

    @api.model
    def get_map_route(self, points):
        """ Road route through ``points`` (list of ``[lat, lng]``) from the routing server set in
        Settings. Nothing is sent when no server is set.

        :return: list of ``[lat, lng]`` along the roads, or ``False`` for straight lines
        """
        url = self.env['ir.config_parameter'].sudo().get_str('om_web_map.osrm_url').strip()
        if not url or len(points or []) < 2 or len(points) > MAX_ROUTE_POINTS:
            return False
        coordinates = ';'.join(f'{float(lng)},{float(lat)}' for lat, lng in points)
        try:
            response = requests.get(
                f"{url.rstrip('/')}/route/v1/driving/{coordinates}",
                params={'overview': 'full', 'geometries': 'geojson'},
                timeout=ROUTE_TIMEOUT,
            )
            response.raise_for_status()
            result = response.json()
            geometry = result['routes'][0]['geometry']['coordinates']
        except (requests.RequestException, ValueError, KeyError, IndexError) as error:
            _logger.warning("Map route request failed: %s", error)
            return False
        return [[lat, lng] for lng, lat in geometry]

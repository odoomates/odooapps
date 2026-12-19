from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_map_tile_url = fields.Char(
        string="Map Tile Server", config_parameter='om_web_map.tile_url',
        help="URL of the map images with {z}, {x} and {y}. Empty: OpenStreetMap.")
    om_map_tile_attribution = fields.Char(
        string="Map Attribution", config_parameter='om_web_map.tile_attribution',
        help="Credit shown on the map, required by most tile servers.")
    om_map_osrm_url = fields.Char(
        string="Routing Server", config_parameter='om_web_map.osrm_url',
        help="URL of an OSRM routing server, e.g. https://router.project-osrm.org. Empty: routes are "
             "drawn as straight lines and no routing service is called.")
    om_map_geocode_batch_size = fields.Integer(
        string="Addresses per Run", config_parameter='om_web_map.geocode_batch_size', default=10,
        help="Addresses located by each run of the scheduled action. The geocoding service is called "
             "one address at a time with a pause between calls.")

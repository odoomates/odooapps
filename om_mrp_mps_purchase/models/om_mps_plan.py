from odoo import api, models


class OmMpsPlan(models.AbstractModel):
    _inherit = 'om.mps.plan'

    @api.model
    def _get_kind_label(self, node):
        if node.kind == 'buy':
            return self.env._("Buy: %s", node.source)
        if node.kind == 'subcontract':
            return self.env._("Subcontract: %s", node.source)
        return super()._get_kind_label(node)

    @api.model
    def _get_request_details(self, plan, node, bucket):
        demand, supply = super()._get_request_details(plan, node, bucket)
        engine = self.env['om.mps.engine'].sudo()
        for day, quantity, line in node.requests:
            if bucket['first'] <= day <= bucket['last']:
                demand.append(self._get_detail(plan, self._get_request_label(line), day, quantity, line.order_id))
        for line in engine._get_request_lines(node.warehouse, node.product.ids):
            day = plan.day(engine._get_request_date(plan, line))
            if bucket['first'] <= day <= bucket['last']:
                supply.append(self._get_detail(
                    plan, self._get_request_label(line), day, engine._get_request_quantity(line), line.order_id))
        return demand, supply

    @api.model
    def _get_request_label(self, line):
        return f'{line.order_id.name} - {line.partner_id.display_name}'

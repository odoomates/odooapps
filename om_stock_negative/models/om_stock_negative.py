from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL, float_compare, float_is_zero, float_round

POLICIES = [
    ('allow', 'Allow'),
    ('warn', 'Warn'),
    ('block', 'Block'),
]


class OmStockNegative(models.AbstractModel):
    """ The rules of the negative stock control, shared by the transfer dialog and the stock engine.

    A shortage is a dict: `key` (product, location, lot, lot name, package and owner the stock is taken
    from), `lines` (the move lines taking it), `needed`, `on_hand`, `remaining` and `missing` in the unit
    of the product, `policy`, `source` (the record the policy comes from), `exception`, and `enforced`
    (False when the operation must go on whatever the policy says).
    """
    _name = 'om.stock.negative'
    _description = 'Negative Stock Control'

    # ------------------------------------------------------------------
    # Policy
    # ------------------------------------------------------------------

    @api.model
    def _get_policy(self, product, location, company):
        """ The first policy set wins: product, its category and the parents of the category, location and
        its parents, warehouse, company.

        :return: tuple (policy, record the policy is set on)
        """
        product = product.sudo().with_company(company)
        if product.om_negative_policy:
            template = product if product._name == 'product.template' else product.product_tmpl_id
            return product.om_negative_policy, template
        category = product.categ_id
        while category:
            if category.om_negative_policy:
                return category.om_negative_policy, category
            category = category.parent_id
        return self._get_location_policy(location, company)

    @api.model
    def _get_location_policy(self, location, company):
        location = location.sudo()
        warehouse = location.warehouse_id
        while location:
            if location.om_negative_policy:
                return location.om_negative_policy, location
            location = location.location_id
        if warehouse.om_negative_policy:
            return warehouse.om_negative_policy, warehouse
        company = company.sudo()
        return company.om_negative_policy or 'allow', company

    @api.model
    def _get_exceptions(self, company):
        return self.env['om.stock.negative.exception'].sudo().search([
            ('company_id', '=', company.id), ('date_end', '>=', fields.Date.context_today(self)),
        ])

    @api.model
    def _can_override(self):
        return self.env.user.has_group('om_stock_negative.group_override')

    # ------------------------------------------------------------------
    # Shortages
    # ------------------------------------------------------------------

    @api.model
    def _get_key(self, line, lot):
        return (
            line.product_id.id, line.location_id.id, lot.id,
            line.lot_name or '' if not lot else '',
            line.package_id.id, (line.picking_id.owner_id or line.owner_id).id,
        )

    @api.model
    def _get_taken_quantities(self, lines):
        """ What the lines take from each place, without looking at what they bring. """
        taken = defaultdict(float)
        for line in lines:
            if line.product_id.is_storable:
                taken[self._get_key(line, line.lot_id)] += line.quantity_product_uom
        return taken

    @api.model
    def _get_candidates(self, lines, previous=None):
        """ The places from which the lines, all together, take stock under a policy other than allow.

        :param previous: what the lines already took before they were changed, from `_get_taken_quantities`.
        """
        lines = lines.filtered(
            lambda line: line.product_id.is_storable
            and not float_is_zero(line.quantity, precision_rounding=line.product_uom_id.rounding))
        # Lots typed by name are only linked to the line when the transfer is done.
        named = lines.filtered(lambda line: line.lot_name and not line.lot_id)
        lots = {}
        if named:
            for lot in self.env['stock.lot'].sudo().search([
                ('product_id', 'in', named.product_id.ids), ('name', 'in', named.mapped('lot_name')),
            ]):
                lots[lot.product_id.id, lot.name, lot.company_id.id] = lot
        taken = defaultdict(float)
        brought = defaultdict(float)
        lines_by_key = defaultdict(list)
        for line in lines:
            lot = line.lot_id
            if not lot and line.lot_name:
                lot = lots.get((line.product_id.id, line.lot_name, line.company_id.id)) \
                    or lots.get((line.product_id.id, line.lot_name, False)) or lot
            key = self._get_key(line, lot)
            if line.location_id.usage in ('internal', 'transit'):
                taken[key] += line.quantity_product_uom
                lines_by_key[key].append(line)
            if previous is None and line.location_dest_id.usage in ('internal', 'transit'):
                product_id, _location, lot_id, lot_name, _package, owner_id = key
                brought[
                    product_id, line.location_dest_id.id, lot_id, lot_name, line.result_package_id.id, owner_id,
                ] += line.quantity_product_uom

        policies = {}
        exceptions = {}
        candidates = []
        for key, key_lines in lines_by_key.items():
            line = key_lines[0]
            needed = taken[key] - brought.get(key, 0.0) - (previous or {}).get(key, 0.0)
            rounding = line.product_id.uom_id.rounding
            if float_compare(needed, 0.0, precision_rounding=rounding) <= 0 \
                    or all(li.is_inventory for li in key_lines):
                continue
            company = line.company_id or line.location_id.company_id or self.env.company
            policy_key = (line.product_id.id, line.location_id.id, company.id, line.picking_id.id)
            if policy_key not in policies:
                policies[policy_key] = line._om_negative_get_policy(company)
            policy, source = policies[policy_key]
            if policy == 'allow':
                continue
            if company not in exceptions:
                exceptions[company] = self._get_exceptions(company)
            candidates.append({
                'key': key,
                'lines': key_lines,
                'product': line.product_id,
                'location': line.location_id,
                'lot': self.env['stock.lot'].browse(key[2]),
                'lot_name': key[3],
                'package': line.package_id,
                'owner': self.env['res.partner'].browse(key[5]),
                'company': company,
                'needed': needed,
                'policy': policy,
                'source': source,
                'exception': exceptions[company].filtered(
                    lambda exception, line=line: exception._matches(line.product_id, line.location_id))[:1],
                'enforced': not any(li._om_negative_must_go_on() for li in key_lines),
            })
        return candidates

    @api.model
    def _get_quant_domain(self, candidates):
        def ids(name):
            return list({candidate[name].id for candidate in candidates} | {False})

        return [
            ('product_id', 'in', [candidate['product'].id for candidate in candidates]),
            ('location_id', 'in', [candidate['location'].id for candidate in candidates]),
            ('lot_id', 'in', ids('lot')),
            ('package_id', 'in', ids('package')),
            ('owner_id', 'in', ids('owner')),
        ]

    @api.model
    def _get_shortages(self, lines, done=False, previous=None):
        """ The places left with a negative quantity by the lines, all together.

        :param done: whether the lines already moved the stock
        """
        candidates = self._get_candidates(lines, previous=previous)
        if not candidates:
            return []
        quantities = {}
        for product, location, lot, package, owner, quantity, reserved in self.env['stock.quant'].sudo()._read_group(
            self._get_quant_domain(candidates),
            ['product_id', 'location_id', 'lot_id', 'package_id', 'owner_id'],
            ['quantity:sum', 'reserved_quantity:sum'],
        ):
            quantities[product.id, location.id, lot.id, package.id, owner.id] = (quantity, reserved)

        shortages = []
        untracked_used = defaultdict(float)
        for candidate in candidates:
            product_id, location_id, lot_id, lot_name, package_id, owner_id = candidate['key']
            rounding = candidate['product'].uom_id.rounding
            quantity = 0.0
            if lot_id or not lot_name:
                quantity = quantities.get((product_id, location_id, lot_id, package_id, owner_id), (0.0, 0.0))[0]
            remaining = quantity if done else quantity - candidate['needed']
            if not done and (lot_id or lot_name) \
                    and float_compare(remaining, 0.0, precision_rounding=rounding) < 0:
                # The engine completes a missing lot with the stock that has no lot.
                untracked = (product_id, location_id, False, package_id, owner_id)
                free = quantities.get(untracked, (0.0, 0.0))
                used = min(max(free[0] - free[1] - untracked_used[untracked], 0.0), -remaining)
                untracked_used[untracked] += used
                remaining += used
            tolerance = max(candidate['product'].om_negative_tolerance, 0.0)
            if float_compare(remaining, -tolerance, precision_rounding=rounding) >= 0:
                continue
            candidate.update({
                'remaining': remaining,
                'on_hand': remaining + candidate['needed'],
                'missing': min(candidate['needed'], -remaining),
            })
            shortages.append(candidate)
        return shortages

    # ------------------------------------------------------------------
    # Stock engine
    # ------------------------------------------------------------------

    @api.model
    def _lock_quants(self, lines, previous=None):
        """ Make the operations that take the same stock under a block policy wait for each other.

        The engine skips a quant locked by another transaction and creates a second one, so both could take the
        last unit. The one that waited here is run again on the new stock when the first one is committed.
        """
        blocked = [
            candidate for candidate in self._get_candidates(lines, previous=previous)
            if candidate['policy'] == 'block' and candidate['enforced'] and not candidate['exception']
        ]
        if not blocked:
            return
        query = self.env['stock.quant'].sudo()._search(self._get_quant_domain(blocked), order='id')
        self.env.execute_query(SQL('%s FOR NO KEY UPDATE', query.select()))

    @api.model
    def _enforce(self, lines, previous=None):
        """ Last check, once the lines moved the stock: refuse what is blocked, log the rest. """
        shortages = self._get_shortages(lines, done=True, previous=previous)
        if not shortages:
            return
        reason = (self.env.context.get('om_negative_reason') or '').strip()
        can_override = bool(reason) and self._can_override()
        refused = []
        for shortage in shortages:
            if shortage['exception']:
                shortage['result'] = 'exception'
            elif shortage['policy'] == 'warn':
                shortage['result'] = 'warned'
            elif not shortage['enforced']:
                shortage['result'] = 'not_enforced'
            elif can_override:
                shortage['result'] = 'overridden'
            else:
                refused.append(shortage)
        if refused:
            raise UserError(self._get_message(refused))
        self._create_logs(shortages, reason)

    @api.model
    def _create_logs(self, shortages, reason):
        return self.env['om.stock.negative.log'].sudo().create([
            self._prepare_log_vals(shortage, reason) for shortage in shortages
        ])

    @api.model
    def _get_message(self, shortages):
        return self.env._(
            "There is not enough stock:\n%(lines)s\n\n"
            "Receive or count the missing products, lower the quantities, or ask a user who may override "
            "negative stock.",
            lines='\n'.join(self._format_shortage(shortage) for shortage in shortages),
        )

    @api.model
    def _format_shortage(self, shortage):
        uom = shortage['product'].uom_id
        place = [
            shortage['location'].sudo().display_name,
            shortage['lot'].sudo().name or shortage['lot_name'],
            shortage['package'].sudo().display_name,
            shortage['owner'].sudo().display_name,
        ]
        return self.env._(
            "- %(product)s (%(place)s): needed %(needed)s, on hand %(on_hand)s, missing %(missing)s %(unit)s",
            product=shortage['product'].display_name,
            place=', '.join(part for part in place if part),
            needed=self._format_quantity(uom, shortage['needed']),
            on_hand=self._format_quantity(uom, shortage['on_hand']),
            missing=self._format_quantity(uom, shortage['missing']),
            unit=uom.name,
        )

    @api.model
    def _format_quantity(self, uom, quantity):
        return f'{float_round(quantity, precision_rounding=uom.rounding):.6f}'.rstrip('0').rstrip('.')

    @api.model
    def _prepare_log_vals(self, shortage, reason):
        document = shortage['lines'][0]._om_negative_document().sudo()
        return {
            'user_id': self.env.user.id,
            'company_id': shortage['company'].id,
            'document_model': document._name,
            'document_id': document.id,
            'document_name': document.display_name,
            'product_id': shortage['product'].id,
            'location_id': shortage['location'].id,
            'lot_id': shortage['lot'].id,
            'package_id': shortage['package'].id,
            'owner_id': shortage['owner'].id,
            'quantity_needed': shortage['needed'],
            'quantity_on_hand': shortage['on_hand'],
            'quantity_missing': shortage['missing'],
            'policy': shortage['policy'],
            'policy_source': shortage['source'].sudo().display_name,
            'result': shortage['result'],
            'reason': reason if shortage['result'] in ('warned', 'overridden') else False,
        }

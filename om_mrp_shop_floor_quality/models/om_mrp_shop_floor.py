from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools import is_html_empty


class OmMrpShopFloor(models.AbstractModel):
    _inherit = 'om.mrp.shop.floor'

    @api.model
    def _quality_checks(self, workorder, production, closing):
        """ The checks of the job: those of its work order; when it closes the order, also those of the
        order itself. The checks of the other work orders belong to their own screen. """
        checks = workorder._om_quality_checks()
        if closing:
            checks |= production._om_quality_checks().filtered(lambda check: not check.workorder_id)
        return checks.sorted('id')

    @api.model
    def _job_steps(self, workorder, production):
        steps = super()._job_steps(workorder, production)
        labels = dict(self.env['om.quality.check']._fields['state']._description_selection(self.env))
        for check in self._quality_checks(workorder, production, self._is_last(workorder, production)):
            result = check.result_summary or ''
            steps.append({
                'id': check.id,
                'key': f'check-{check.id}',
                'kind': 'check',
                'name': check.title or check.point_id.name or check.name,
                'label': self.env._("Check") if check.state == 'todo' else labels[check.state],
                'result': ' - '.join(filter(None, [check.lot_id.name, result])),
                'required': check.is_blocking,
                'unit': '',
                'note': '' if is_html_empty(check.instructions) else check.instructions,
                'image': '',
                'document': '',
                'done': check.state == 'passed' or check.is_overridden,
                'failed': check.state == 'failed' and not check.is_overridden,
                'value': '',
            })
        return steps

    @api.model
    def open_step(self, kind, job_id, key):
        if not str(key).startswith('check-'):
            return super().open_step(kind, job_id, key)
        workorder, production = self._get_job(kind, job_id)
        check = self._quality_checks(workorder, production, True).filtered(lambda c: f'check-{c.id}' == key)
        if not check:
            raise UserError(self.env._("This quality check is not on the order anymore."))
        return check._action_open_dialog(title=check.title or check.name)

    @api.model
    def finish(self, kind, job_id, token, close=True, answers=None):
        """ The blocking checks first. Those of the finished lots are created here, and stay, so that
        the operator can record them before trying again. """
        workorder, production = self._get_job(kind, job_id)
        self._lock(production)
        started = workorder.state == 'progress' if workorder else production.state in ('progress', 'to_close')
        is_open = started and production.state not in ('done', 'cancel')
        if is_open and (not token or token == self._token(workorder, production)):
            closing = close and self._is_last(workorder, production)
            if closing:
                production._om_quality_create_lot_checks()
            blocking = self._quality_checks(workorder, production, closing).filtered('blocking_pending')
            if blocking:
                names = [' '.join(filter(None, [check.title or check.name, check.lot_id.name])) for check in blocking]
                message = self.env._("Quality checks to pass first: %s.", ', '.join(names))
                return self._feedback(
                    'error', message, job=self._job_data(workorder, production),
                    action=blocking._action_open_dialog(title=self.env._("Quality Checks to Pass"), message=message))
        return super().finish(kind, job_id, token, close=close, answers=answers)

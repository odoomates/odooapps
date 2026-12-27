from odoo.http import request, route

from odoo.addons.web.controllers.action import Action
from odoo.addons.web.controllers.dataset import DataSet


class PenDataSet(DataSet):

    @route()
    def call_button(self, model, method, args, kwargs, path=None):
        """ A button that needs an approval shows the approval dialog instead of running. """
        request.om_pen_approval_dialog = True
        return super().call_button(model, method, args, kwargs, path=path)


class PenAction(Action):

    @route()
    def run(self, action_id, context=None):
        """ The same for a server action, started from a button or from the Action menu. """
        if context:
            request.update_context(**context)
        run = super().run
        return request.env['om.pen.approval.rule']._start_action(
            [action_id], lambda: run(action_id, context=context), dialog=True)

    @route()
    def load_breadcrumbs(self, actions):
        """ Opening a page again never runs an action that needs an approval. """
        Rule = request.env['om.pen.approval.rule']
        if Rule._checked_buttons():
            actions = [{**action, 'action': -1} if Rule._is_checked_action(action.get('action')) else action
                       for action in actions]
        return super().load_breadcrumbs(actions)

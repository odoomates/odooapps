from odoo import api, fields, models

# words of a job method (after _connector_job_) and the kind of job they tell, the first that matches
KIND_WORDS = [
    ('refund', 'refund'), ('creditmemo', 'refund'),
    ('stock', 'stock'),
    ('customer', 'customer'), ('compan', 'customer'),
    ('product', 'product'), ('price', 'product'), ('categor', 'product'),
    ('order', 'order'), ('fulfill', 'order'), ('ship', 'order'), ('complete', 'order'), ('cancel', 'order'),
    ('invoice', 'order'),
]
# words of an error and the problem they tell, the first that matches
PROBLEM_WORDS = [
    ('tax', ('tax',)),
    ('product', ('sku', 'product', 'variant')),
    ('address', ('country', 'zip', 'postcode', 'postal code', 'address', 'province', 'region', 'email')),
]


class OmConnectorBackendMixin(models.AbstractModel):
    """ What a connection tells about its jobs: their kind (orders, products, stock…) for the Jobs
    dashboard and filters, and the reason of a failure for the Problems list. """
    _inherit = 'om.connector.backend.mixin'

    partner_create_state = fields.Boolean(
        string='Create Missing States',
        help="A state (province, region) of an address of the shop that Odoo does not have is created in its "
             "country, with its code and name. Off: the address gets no state.")

    def _connector_job_context(self):
        """ The context the jobs of this connection run with. """
        self.ensure_one()
        return {'connector_create_state': True} if self.partner_create_state else {}

    @api.model
    def _connector_job_kinds(self):
        """ ``{job method: kind}`` of the jobs of this connector: ``order``, ``product``, ``stock``,
        ``customer``, ``refund`` or ``other``. A method not listed gets its kind from its name. """
        return {}

    @api.model
    def _connector_job_kind(self, method_name):
        kind = self._connector_job_kinds().get(method_name)
        if kind:
            return kind
        name = (method_name or '').removeprefix('_connector_job_')
        return next((kind for word, kind in KIND_WORDS if word in name), 'other')

    def _connector_job_problem(self, job, error, exception=None):
        """ Why ``job`` failed for good, from its ``error`` (and the ``exception`` raised): ``product``
        (an unknown or unmapped product), ``tax``, ``address`` or ``other``. A connector reads its own
        errors, e.g. with ``_connector_problem_by_words``. """
        return getattr(exception, 'connector_problem', None) or 'other'

    @api.model
    def _connector_problem_by_words(self, error, words=None):
        """ The problem told by the words of ``error`` (see ``PROBLEM_WORDS``), or None. """
        text = (error or '').lower()
        return next((problem for problem, keys in (words or PROBLEM_WORDS) if any(key in text for key in keys)), None)

    def _connector_problem_action(self, job):
        """ The action that opens what fixes the failure of ``job`` (e.g. the product mappings of the
        connection for an unmapped product), or None for the record of the job, else the connection. """
        return None

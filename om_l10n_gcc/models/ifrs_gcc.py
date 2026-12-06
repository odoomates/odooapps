"""The IFRS statements of the companies of the GCC countries: the generic layout with the wording used in the
region, printed in English and Arabic side by side when the statements are bilingual. A country module (UAE,
Saudi Arabia...) subclasses ``GccLayout`` with the accounts of its chart."""
from odoo.tools.translate import LazyTranslate

from odoo.addons.om_account_ifrs.models.ifrs import IfrsLayout

from .gcc import COUNTRIES

_lt = LazyTranslate(__name__)


class GccLayout(IfrsLayout):
    key = 'gcc'
    COUNTRIES = COUNTRIES
    SECOND_LANGUAGE = 'ar_001'
    CATEGORY_LABELS = {
        **IfrsLayout.CATEGORY_LABELS,
        'eosb': _lt("Employees' end of service benefits"),
    }
    LABELS = {
        **IfrsLayout.LABELS,
        'eosb': _lt("Employees' end of service benefits"),
        'cf_eosb': _lt("Increase/(decrease) in end of service benefits and provisions"),
    }

from . import models
from . import wizard


def _post_init_hook(env):
    env['account.tax']._om_tds_link_sections()

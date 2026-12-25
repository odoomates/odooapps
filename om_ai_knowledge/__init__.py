from . import models


def _post_init_hook(env):
    env['om.ai.knowledge.passage']._trigger_update()

from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.om_whatsapp_bot.tests.common import BotCase


@tagged('post_install', '-at_install')
class TestBotAi(BotCase):

    def test_one_of_the_two(self):
        """ Neither is switched on where the other answers. """
        with self.assertRaises(ValidationError):
            self.account.om_ai_active = True
        self.bot.action_disable()
        self.account.om_ai_active = True
        with self.assertRaises(Exception) as caught:
            self.bot.action_enable()
        self.assertIn('AI assistant', str(caught.exception))
        self.account.om_ai_active = False
        self.bot.action_enable()

    def test_never_together(self):
        """ Both on all the same (an import, two users at the same moment):
        the assistant answers, the bot does not. """
        self._receive('Hi', run=False)
        # SQL: the check does not see what the other user is saving
        self.env.cr.execute('UPDATE om_social_account SET om_ai_active = true WHERE id = %s', [self.account.id])
        self.env.invalidate_all()
        self._run()
        self._receive('menu')
        self.assertEqual(self._said(), [])
        self.assertEqual(self.env['om.ai.whatsapp.job'].search_count(
            [('conversation_id.account_id', '=', self.account.id)]), 1)
        # and the other way: what the assistant had to answer, it does not any more
        self.account.om_ai_active = False
        with patch.object(type(self.env['om.ai.whatsapp.conversation']), '_om_ai_run') as run:
            self.env['om.ai.whatsapp.job'].search([])._process()
        self.assertFalse(run.called)
        self._receive('menu')
        self.assertEqual(len(self._said()), 1)

    def test_person_of_the_assistant(self):
        """ The assistant gave the chat to a person, then the bot replaced
        it: the person has the chat still. """
        self.bot.action_disable()
        channel = self.account._om_social_get_channel(self.NUMBER, self.alice)
        self.env['om.ai.whatsapp.conversation']._om_ai_get(channel).write(
            {'state': 'human', 'handover_user_id': self.user.id})
        self.bot.action_enable()
        self._receive('menu')
        self.assertEqual((self._said(), self._chat().person_id), ([], self.user))

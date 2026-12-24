from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_ai_chat_model_id = fields.Many2one('om.ai.model', string='AI Chat Model', domain=[('cap_chat', '=', True)])
    om_ai_fast_model_id = fields.Many2one('om.ai.model', string='AI Fast Model', domain=[('cap_chat', '=', True)])
    om_ai_vision_model_id = fields.Many2one('om.ai.model', string='AI Vision Model',
                                            domain=[('cap_vision', '=', True)])
    om_ai_embeddings_model_id = fields.Many2one('om.ai.model', string='AI Embeddings Model',
                                                domain=[('cap_embeddings', '=', True)])
    om_ai_backup_model_id = fields.Many2one('om.ai.model', string='AI Backup Model', domain=[('cap_chat', '=', True)])
    om_ai_backup_outside = fields.Boolean(string='Local Models May Use an Outside Backup')
    om_ai_paused = fields.Boolean(string='Pause AI', groups='om_ai.group_ai_manager')
    om_ai_pause_message = fields.Char(string='AI Pause Message', translate=True, groups='om_ai.group_ai_manager')
    om_ai_user_daily_tokens = fields.Integer(string='AI Tokens per User per Day')
    om_ai_user_daily_cost = fields.Float(string='AI Cost per User per Day (USD)', digits=(16, 4))
    om_ai_company_daily_tokens = fields.Integer(string='AI Tokens per Company per Day')
    om_ai_company_daily_cost = fields.Float(string='AI Cost per Company per Day (USD)', digits=(16, 4))
    om_ai_log_content = fields.Boolean(string='Log AI Requests and Answers')
    om_ai_editor_provider = fields.Boolean(string='Editor Text Generation with Own Provider')
    om_ai_assistant_tools = fields.Boolean(string='AI Assistant Looks Up Records', default=True)

    def write(self, vals):
        paused = self.sudo().filtered('om_ai_paused') if 'om_ai_paused' in vals else self.browse()
        res = super().write(vals)
        resumed = paused.filtered(lambda company: not company.om_ai_paused)
        if resumed:
            resumed._om_ai_on_resume()
        return res

    def _om_ai_on_resume(self):
        """Hook: the AI works again in these companies, start the queues that waited."""
        self.env.ref('om_ai.ir_cron_om_ai_chat').sudo()._trigger()

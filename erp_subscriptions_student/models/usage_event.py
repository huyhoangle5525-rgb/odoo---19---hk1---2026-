from odoo import api, fields, models

class UsageEvent(models.Model):
    _name = "sub.usage.event"
    _description = "Usage Event"

    subscription_id = fields.Many2one("sub.subscription", required=True, ondelete="cascade")
    metric = fields.Char(required=True, default="API Calls")
    quantity = fields.Float(required=True, default=1.0)
    unit_price = fields.Float(required=True, default=1.0)
    amount = fields.Float(compute="_compute_amount", store=True)
    event_date = fields.Datetime(default=fields.Datetime.now)

    @api.depends("quantity", "unit_price")
    def _compute_amount(self):
        for rec in self:
            rec.amount = rec.quantity * rec.unit_price
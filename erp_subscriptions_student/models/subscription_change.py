from odoo import fields, models

class SubscriptionChange(models.Model):
    _name = "sub.change"
    _description = "Subscription Plan Change"

    subscription_id = fields.Many2one("sub.subscription", required=True, ondelete="cascade")
    old_plan = fields.Char(readonly=True)
    new_plan = fields.Char(required=True)
    new_price = fields.Float(required=True)
    change_date = fields.Date(default=fields.Date.today)
    state = fields.Selection([("draft", "Draft"), ("applied", "Applied")], default="draft")

    def action_apply(self):
        for rec in self:
            rec.old_plan = rec.subscription_id.plan_name
            rec.subscription_id.write({
                "plan_name": rec.new_plan,
                "price_unit": rec.new_price,
            })
            rec.state = "applied"
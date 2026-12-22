from odoo import fields, models

class Subscription(models.Model):
    _name = "sub.subscription"
    _description = "Student Subscription"

    name = fields.Char(required=True, default="SUB-001")
    partner_id = fields.Many2one("res.partner", string="Customer", required=True)
    plan_name = fields.Char(string="Current Plan", default="Basic")
    price_unit = fields.Float(string="Recurring Price", default=100.0)
    state = fields.Selection(
        [("draft", "Draft"), ("active", "Active"), ("paused", "Paused"), ("closed", "Closed")],
        default="active",
        required=True,
    )
    billing_period_ids = fields.One2many("sub.billing.period", "subscription_id", string="Billing Periods")
    change_ids = fields.One2many("sub.change", "subscription_id", string="Plan Changes")
    usage_event_ids = fields.One2many("sub.usage.event", "subscription_id", string="Usage Events")

    def action_pause(self):
        for rec in self:
            rec.state = "paused"

    def action_resume(self):
        for rec in self:
            rec.state = "active"
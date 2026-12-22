from datetime import date, timedelta
from odoo import api, fields, models
from odoo.exceptions import UserError

class BillingPeriod(models.Model):
    _name = "sub.billing.period"
    _description = "Billing Period"

    name = fields.Char(required=True, default="BP-2026-01")
    subscription_id = fields.Many2one("sub.subscription", required=True, ondelete="cascade")
    date_start = fields.Date(required=True, default=fields.Date.today)
    date_end = fields.Date(required=True, default=lambda self: date.today() + timedelta(days=30))
    amount = fields.Float(compute="_compute_amount", store=True)
    invoice_id = fields.Many2one("account.move", string="Invoice", readonly=True)
    state = fields.Selection([("draft", "Draft"), ("invoiced", "Invoiced")], default="draft")

    @api.depends("subscription_id.price_unit", "subscription_id.usage_event_ids.quantity")
    def _compute_amount(self):
        for rec in self:
            usage_total = sum(rec.subscription_id.usage_event_ids.mapped("amount"))
            rec.amount = rec.subscription_id.price_unit + usage_total

    def action_create_invoice(self):
        for rec in self:
            if rec.invoice_id:
                raise UserError("Invoice already exists for this billing period.")
            move = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": rec.subscription_id.partner_id.id,
                "invoice_line_ids": [(0, 0, {
                    "name": f"{rec.subscription_id.name} - {rec.name}",
                    "quantity": 1,
                    "price_unit": rec.amount,
                })],
            })
            rec.invoice_id = move.id
            rec.state = "invoiced"

    @api.model
    def cron_auto_invoice(self):
        drafts = self.search([("state", "=", "draft"), ("date_end", "<=", fields.Date.today())])
        drafts.action_create_invoice()
from odoo.tests.common import TransactionCase

class TestBillingUsage(TransactionCase):
    def test_billing_and_usage(self):
        partner = self.env["res.partner"].create({"name": "Test Customer"})
        sub = self.env["sub.subscription"].create({
            "name": "SUB-TEST",
            "partner_id": partner.id,
            "price_unit": 100.0,
        })
        self.env["sub.usage.event"].create({
            "subscription_id": sub.id,
            "quantity": 10,
            "unit_price": 2.0,
        })
        bp = self.env["sub.billing.period"].create({
            "name": "BP-TEST",
            "subscription_id": sub.id,
        })
        self.assertEqual(bp.amount, 120.0)
        bp.action_create_invoice()
        self.assertEqual(bp.state, "invoiced")
        self.assertTrue(bp.invoice_id)
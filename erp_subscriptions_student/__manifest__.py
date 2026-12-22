{
    "name": "ERP Subscriptions (Student TV3)",
    "version": "19.0.1.0.0",
    "summary": "Billing Periods, Invoices, Plan Changes, Usage Events & Cron",
    "category": "Sales/Subscriptions",
    "depends": ["base", "account"],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/student_views.xml",
    ],
    "installable": True,
    "application": True,
    "license": "LGPL-3",
}
{
    "name": "Purchase Request to Agreement",
    "version": "1.0.0",
    "summary": "Create Purchase Agreements from Approval Requests (one request -> one agreement)",
    "author": "Your Company",
    "website": "https://example.com",
    "category": "Purchases",
    "license": "LGPL-3",
    "depends": ["approvals", "purchase_requisition"],
    "data": [
        "data/ir_sequence_data.xml",
        "views/approval_request_views.xml",
        "views/purchase_agreement_views.xml",
        "security/ir.model.access.csv",
        'security/approval_product_supplier_line_security.xml',
    ],
    "installable": True,
    "application": False
}
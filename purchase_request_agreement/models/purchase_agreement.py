from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PurchaseAgreement(models.Model):
    _name = 'purchase.agreement'
    _description = 'Purchase Agreement'
    _order = 'id desc'

    name = fields.Char(
        string='Agreement Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _('New')
    )
    approval_request_id = fields.Many2one(
        'approval.request',
        string='Approval Request',
        required=True,
        ondelete='cascade'
    )
    vendor_id = fields.Many2one(
        'res.partner',
        string='Vendor',
        required=True,
        domain="[('supplier_rank', '>', 0)]"
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('sent', 'Sent'),
        ('approved', 'Approved'),
        ('done', 'Done'),
        ('cancel', 'Cancelled')
    ], string='Status', default='draft')
    
    agreement_line_ids = fields.One2many(
        'purchase.agreement.line',
        'agreement_id',
        string='Agreement Lines'
    )
    
    purchase_order_id = fields.Many2one(
        'purchase.order',
        string='Purchase Order',
        readonly=True
    )
    
    total_amount = fields.Monetary(
        string='Total Amount',
        compute='_compute_total_amount',
        currency_field='currency_id',
        store=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id
    )
    
    date_start = fields.Date(string='Start Date', default=fields.Date.today)
    date_end = fields.Date(string='End Date')
    
    @api.model
    def create(self, vals):
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('purchase.agreement') or _('New')
        return super(PurchaseAgreement, self).create(vals)
    
    @api.depends('agreement_line_ids.subtotal')
    def _compute_total_amount(self):
        for agreement in self:
            agreement.total_amount = sum(agreement.agreement_line_ids.mapped('subtotal'))
    
    def action_create_purchase_order(self):
        """Create Purchase Order from Agreement"""
        self.ensure_one()
        
        if not self.agreement_line_ids:
            raise UserError(_("No agreement lines found."))
        
        # Create purchase order lines
        po_lines = []
        for line in self.agreement_line_ids:
            po_lines.append((0, 0, {
                'product_id': line.product_id.id,
                'product_qty': line.product_qty,
                'price_unit': line.price_unit,
                'product_uom': line.product_uom_id.id,
                'name': line.product_id.name,
            }))
        
        # Create purchase order
        po_vals = {
            'partner_id': self.vendor_id.id,
            'approval_request_id': self.approval_request_id.id,
            'order_line': po_lines,
            'currency_id': self.currency_id.id,
            'date_order': fields.Date.today(),
        }
        
        purchase_order = self.env['purchase.order'].create(po_vals)
        self.purchase_order_id = purchase_order.id
        
        # Debug: Check if Purchase Order was created with correct approval_request_id
        print(f"DEBUG: Created PO {purchase_order.name} with approval_request_id: {purchase_order.approval_request_id.id if purchase_order.approval_request_id else 'None'}")
        
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.order',
            'view_mode': 'form',
            'res_id': purchase_order.id,
            'target': 'current',
        }


class PurchaseAgreementLine(models.Model):
    _name = 'purchase.agreement.line'
    _description = 'Purchase Agreement Line'

    agreement_id = fields.Many2one(
        'purchase.agreement',
        string='Agreement',
        required=True,
        ondelete='cascade'
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True
    )
    product_qty = fields.Float(
        string='Quantity',
        required=True,
        default=1.0
    )
    price_unit = fields.Float(
        string='Unit Price',
        required=True
    )
    product_uom_id = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        related='product_id.uom_po_id',
        store=True
    )
    subtotal = fields.Monetary(
        string='Subtotal',
        compute='_compute_subtotal',
        currency_field='currency_id',
        store=True
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='agreement_id.currency_id',
        store=True
    )
    
    @api.depends('product_qty', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.product_qty * line.price_unit


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'
    
    approval_request_id = fields.Many2one(
        'approval.request',
        string='Approval Request',
        ondelete='set null'
    )
    agreement_ids = fields.One2many(
        'purchase.agreement',
        'purchase_order_id',
        string='Agreements'
    )

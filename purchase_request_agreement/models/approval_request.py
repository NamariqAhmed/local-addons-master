from odoo import models, fields, api, _
from odoo.exceptions import UserError,  ValidationError

class ApprovalRequest(models.Model):
    _inherit = "approval.request"
    
    # Existing fields from your module
    product_line_ids = fields.One2many('approval.product.line', 'approval_request_id', string='Product Lines')
    supplier_line_ids = fields.One2many('approval.product.supplier.line', 'approval_request_id', string='Suppliers')
    hide_location = fields.Boolean(string="Hide Location")
    has_purchase_agreement = fields.Boolean(
        string="Has Purchase Agreement",
        compute='_compute_has_purchase_agreement', 
        store=False
    )
    
    # Field to track if agreements have been created
    alternative_po_created = fields.Boolean(string="Alternative PO Created", default=False)
    
    # Field to link to purchase agreements (required for view inheritance)
    # purchase_agreement_ids = fields.One2many('purchase.agreement', 'approval_request_id', string='Purchase Agreements')
    
    # Field to link to purchase orders
    purchase_order_ids = fields.One2many('purchase.order', 'approval_request_id', string='Purchase Orders')
    purchase_order_count = fields.Integer(
        string='Purchase Order Count',
        compute='_compute_purchase_order_count'
    )

    @api.constrains('supplier_line_ids')
    def _check_minimum_vendors(self):
        """Ensure at least three vendors are selected in supplier lines."""
        for record in self:
            if record.supplier_line_ids:
                unique_vendors = len(set(record.supplier_line_ids.mapped('vendor_ids')))
                if unique_vendors < 3:
                    raise ValidationError(_("You must select at least three  vendors in the Suppliers tab."))

    @api.depends('supplier_line_ids.purchase_agreement_id')
    def _compute_has_purchase_agreement(self):
        """Check if any supplier line has a purchase agreement."""
        for record in self:
            record.has_purchase_agreement = any(line.purchase_agreement_id for line in record.supplier_line_ids)
    
    @api.depends('purchase_order_ids')
    def _compute_purchase_order_count(self):
        """Compute the number of purchase orders."""
        for record in self:
            record.purchase_order_count = len(record.purchase_order_ids)

    def create_alternatives_all_suppliers(self):
        """Create Purchase Orders with alternatives for all suppliers from Approval Request."""
        self.ensure_one()
        
        # Get all unique vendors from supplier lines
        all_vendors = self.supplier_line_ids.mapped('vendor_ids').filtered('id')
        if not all_vendors:
            raise UserError(_("No vendors found in supplier lines."))

        # Create main Purchase Order with first vendor
        main_po = None
        alternative_pos = []
        
        for vendor in all_vendors:
            # Get supplier lines that have this vendor
            supplier_lines = self.supplier_line_ids.filtered(lambda l: vendor in l.vendor_ids)
            if supplier_lines:
                # Create purchase order lines from supplier lines
                po_lines = []
                for line in supplier_lines:
                    # Get price from vendor pricelist
                    price_unit = self._get_vendor_price(line.product_id, vendor)
                    
                    po_lines.append((0, 0, {
                        'product_id': line.product_id.id,
                        'product_qty': line.product_qty,
                        'price_unit': price_unit,
                        'product_uom': line.product_id.uom_po_id.id,
                        'name': line.product_id.name,
                    }))
                
                # Create purchase order
                po_vals = {
                    'partner_id': vendor.id,
                    'approval_request_id': self.id,
                    'order_line': po_lines,
                    'currency_id': self.env.company.currency_id.id,
                    'date_order': fields.Date.today(),
                }
                
                purchase_order = self.env['purchase.order'].create(po_vals)
                
                if not main_po:
                    main_po = purchase_order
                else:
                    alternative_pos.append(purchase_order)

        # Link alternative POs to main PO using standard Odoo alternative mechanism
        if alternative_pos and main_po:
            # Create a purchase group to link all POs as alternatives
            purchase_group = self.env['purchase.order.group'].create({
                'order_ids': [(6, 0, [main_po.id] + [po.id for po in alternative_pos])]
            })
            
            # Debug: Print group info
            print(f"DEBUG: Created purchase group with {len([main_po] + alternative_pos)} POs")
            print(f"DEBUG: Main PO: {main_po.name}, Alternative POs: {[po.name for po in alternative_pos]}")

        self.alternative_po_created = True
        
        # Refresh the purchase order relationship
        self.env.cr.commit()
        self._compute_purchase_order_count()

        # Open main PO
        if main_po:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'purchase.order',
                'view_mode': 'form',
                'res_id': main_po.id,
                'target': 'current',
                'context': {
                    'form_view_initial_mode': 'edit',
                },
            }
        else:
            return {'type': 'ir.actions.act_window_close'}
    
    def _get_vendor_price(self, product, vendor):
        """Get price from vendor pricelist for the product."""
        supplier_info = self.env['product.supplierinfo'].search([
            ('product_tmpl_id', '=', product.product_tmpl_id.id),
            ('partner_id', '=', vendor.id)
        ], limit=1)
        
        if supplier_info:
            return supplier_info.price
        else:
            # Fallback to product's standard price
            return product.standard_price
    
    def action_view_purchase_orders(self):
        """Open Purchase Orders list view for this approval request."""
        self.ensure_one()
        
        if not self.purchase_order_ids:
            raise UserError(_("No Purchase Orders found for this Approval Request."))
        
        # Show list view of Purchase Orders created from this Approval Request
        return {
            'type': 'ir.actions.act_window',
            'name': _('Purchase Orders'),
            'res_model': 'purchase.order',
            'view_mode': 'tree,form',
            'domain': [('id', 'in', self.purchase_order_ids.ids)],
            'target': 'current',
            'context': {
                'default_approval_request_id': self.id,
            },
        }

    
    @api.onchange('product_line_ids')
    def _onchange_product_id_suppliers(self):
        print("Namariq")
        for line in self:
            if not line.product_line_ids:
                line.supplier_line_ids = [(5, 0, 0)]  # Clear existing records
                continue
            
            supplier_vals = []
            for product_line in line.product_line_ids:
                if product_line.product_id:
                    supplier_vals.append((0, 0, {
                        'product_id': product_line.product_id.id,
                        # 'vendor_id': self.env['product.supplierinfo'].search([
                        #     ('product_tmpl_id', '=', product_line.product_id.product_tmpl_id.id)
                        # ]).partner_id.id,
                        'price_unit': product_line.price_unit,
                        # 'product_qty': product_line.product_qty,
                    }))
            
            line.supplier_line_ids = supplier_vals


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'
    
    approval_request_id = fields.Many2one(
        'approval.request',
        string='Approval Request',
        ondelete='set null'
    )
             

    
class ApprovalProductLine(models.Model):
    _inherit = "approval.product.line"

    approval_request_id = fields.Many2one('approval.request', string='Approval Request' ,required=True,      # يضمن عدم إنشاء خطوط بدون طلب
    ondelete='cascade')
    vendor_id = fields.Many2one('res.partner', string='Vendors', domain="[('supplier_rank', '>', 0)]")
    price_unit = fields.Float(string='Unit Price', readonly=True)
     # Additional fields
    product_uom_id = fields.Many2one('uom.uom', string='Unit of Measure', related='product_id.uom_id')
    product_qty = fields.Float(string='Quantity', default=1.0, required=True)
    date_required = fields.Date(string='Required Date', default=fields.Date.today)
    description = fields.Text(string='Description')


    
    
class ApprovalProductSupplierLine(models.Model):
    _name = 'approval.product.supplier.line'
    _description = 'Suppliers for Approval Product Line'

    approval_request_id = fields.Many2one('approval.request', string='Approval Request', ondelete='cascade', required=True)
    product_line_id = fields.Many2one('approval.product.line', string='Product Line', ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product')
    price_unit = fields.Float(string='Unit Price', compute='_compute_price_unit', store=True)
    product_qty = fields.Float(string='Quantity', default=1.0)
    vendor_ids = fields.Many2many('res.partner', string='Vendors', domain="[('supplier_rank', '>', 0)]")
    purchase_agreement_id = fields.Many2one('purchase.requisition', string='Purchase Agreement', ondelete='set null', readonly=True)
    # Additional fields
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)
    subtotal = fields.Monetary(string='Subtotal', compute='_compute_subtotal', currency_field='currency_id')
    lead_time = fields.Integer(string='Lead Time (Days)', default=0)
    is_preferred = fields.Boolean(string='Preferred Supplier', default=False)
    notes = fields.Text(string='Notes')
    product_uom_id = fields.Many2one('uom.uom', string='Unit of Measure', related='product_id.uom_po_id')
    
    # Vendor-specific product availability
    available_vendor_products = fields.Many2many(
        'product.product',
        string='Available Products for Selected Vendors',
        compute='_compute_available_vendor_products'
    )

    @api.depends('product_qty', 'price_unit')
    def _compute_subtotal(self):
        """Compute subtotal for each line."""
        for line in self:
            line.subtotal = line.product_qty * line.price_unit
    
    @api.depends('vendor_ids', 'product_id')
    def _compute_price_unit(self):
        """Compute price unit from vendor pricelist."""
        for line in self:
            if line.product_id and line.vendor_ids:
                # Get the first vendor's price (you can modify this logic as needed)
                vendor = line.vendor_ids[0]
                supplier_info = self.env['product.supplierinfo'].search([
                    ('product_tmpl_id', '=', line.product_id.product_tmpl_id.id),
                    ('partner_id', '=', vendor.id)
                ], limit=1)
                
                if supplier_info:
                    line.price_unit = supplier_info.price
                else:
                    line.price_unit = line.product_id.standard_price
            else:
                line.price_unit = 0.0
    
    @api.depends('vendor_ids')
    def _compute_available_vendor_products(self):
        """Compute products available for selected vendors."""
        for line in self:
            if line.vendor_ids:
                # Get products that have supplier info for the selected vendors
                supplier_infos = self.env['product.supplierinfo'].search([
                    ('partner_id', 'in', line.vendor_ids.ids)
                ])
                products = supplier_infos.mapped('product_tmpl_id.product_variant_ids')
                line.available_vendor_products = products
            else:
                line.available_vendor_products = False
    
    @api.onchange('vendor_ids')
    def _onchange_vendor_ids(self):
        """Update product domain when vendors change."""
        if self.vendor_ids:
            # Filter products to only show those available for selected vendors
            supplier_infos = self.env['product.supplierinfo'].search([
                ('partner_id', 'in', self.vendor_ids.ids)
            ])
            product_ids = supplier_infos.mapped('product_tmpl_id.product_variant_ids').ids
            
            return {
                'domain': {
                    'product_id': [('id', 'in', product_ids)]
                }
            }
        else:
            return {
                'domain': {
                    'product_id': []
                }
            }
            

    
    
"""Field specs for every Restaurant DocType. See gen.py."""


def F(fieldname, ftype, label, **o):
	return ("F", fieldname, ftype, label, o)


def S(label="", **o):
	return ("S", label, o)


def C(**o):
	return ("C", o)


DOCTYPES = []
EXTRA_STRINGS = []

CHANNELS = "Dine-in\nTakeaway\nDelivery\nAggregator"
ORDER_STATUS = "Open\nPaid\nCancelled"
LINE_STATUS = "Draft\nNew\nPreparing\nReady\nServed\nVoid"
DELIVERY_STATUS = "Pending\nOn The Way\nDelivered\nFailed"
MOD_KINDS = "Add\nRemove\nNote"

# --------------------------------------------------------------------------- set-up data
DOCTYPES.append(dict(
	name="Restaurant Branch", autoname="field:branch_name", title_field="branch_name", icon="fa fa-building",
	search_fields="branch_name,brand,company", perms="master",
	fields=[
		F("branch_name", "Data", "Branch Name", reqd=1, unique=1, in_list_view=1),
		F("brand", "Data", "Brand", in_list_view=1, description="Optional. Use it when one company runs several restaurant brands."),
		F("company", "Link", "Company", options="Company", reqd=1, in_list_view=1),
		F("enabled", "Check", "Enabled", default="1", in_list_view=1),
		S("Accounting and Stock", name="accounting_section"),
		F("warehouse", "Link", "Warehouse", options="Warehouse", reqd=1, description="Ingredients are issued from this warehouse when an order is closed."),
		F("cost_center", "Link", "Cost Center", options="Cost Center"),
		F("price_list", "Link", "Price List", options="Price List", description="Optional. A dish found in this price list is sold at that price; otherwise its menu price."),
		F("default_customer", "Link", "Walk-in Customer", options="Customer", reqd=1, description="The customer used on invoices when the order has no customer."),
		F("taxes_template", "Link", "Sales Taxes and Charges Template", options="Sales Taxes and Charges Template", description="Optional. Taxes come from your own company set-up, nothing is assumed."),
	],
))

DOCTYPES.append(dict(
	name="Kitchen Station", autoname="field:station_name", title_field="station_name", icon="fa fa-fire",
	search_fields="station_name", perms="master",
	fields=[
		F("station_name", "Data", "Station Name", reqd=1, unique=1, in_list_view=1),
		F("enabled", "Check", "Enabled", default="1", in_list_view=1),
	],
))

DOCTYPES.append(dict(
	name="Menu Category", autoname="field:category_name", title_field="category_name", icon="fa fa-list",
	search_fields="category_name", perms="master",
	fields=[
		F("category_name", "Data", "Category Name", reqd=1, unique=1, in_list_view=1),
		F("station", "Link", "Kitchen Station", options="Kitchen Station", in_list_view=1, description="Dishes of this category go to this station unless a dish says otherwise."),
		F("sort_order", "Int", "Sort Order", in_list_view=1),
		F("enabled", "Check", "Enabled", default="1", in_list_view=1),
	],
))

DOCTYPES.append(dict(
	name="Menu Modifier", istable=True,
	fields=[
		F("label", "Data", "Label", reqd=1, in_list_view=1),
		F("kind", "Select", "Kind", options=MOD_KINDS, default="Add", reqd=1, in_list_view=1),
		F("price", "Currency", "Extra Price", in_list_view=1, description="Charged for an Add. Empty = free."),
		F("ingredient", "Link", "Ingredient", options="Item", description="Add: issued from stock. Remove: taken off the recipe. Leave empty for a note."),
		F("qty", "Float", "Quantity", in_list_view=1),
	],
))

DOCTYPES.append(dict(
	name="Recipe Line", istable=True,
	fields=[
		F("ingredient", "Link", "Ingredient", options="Item", reqd=1, in_list_view=1),
		F("qty", "Float", "Quantity", reqd=1, in_list_view=1),
		F("uom", "Link", "Unit", options="UOM", fetch_from="ingredient.stock_uom", read_only=1, in_list_view=1),
	],
))

DOCTYPES.append(dict(
	name="Menu Item", autoname="field:item_name", title_field="item_name", icon="fa fa-cutlery",
	search_fields="item_name,category", perms="master",
	fields=[
		F("item_name", "Data", "Dish Name", reqd=1, unique=1, in_list_view=1),
		F("category", "Link", "Category", options="Menu Category", reqd=1, in_list_view=1),
		F("item", "Link", "Invoice Item", options="Item", reqd=1, description="The ERPNext item used on the invoice for this dish."),
		F("rate", "Currency", "Menu Price", reqd=1, in_list_view=1, description="Type your own price."),
		F("enabled", "Check", "Enabled", default="1", in_list_view=1),
		F("station", "Link", "Kitchen Station", options="Kitchen Station", description="Empty = the category's station."),
		F("image", "Attach Image", "Image"),
		S("Add-ons and Changes", name="modifiers_section"),
		F("modifiers", "Table", "Modifiers", options="Menu Modifier"),
		S("Recipe", name="recipe_section"),
		F("recipe", "Table", "Recipe", options="Recipe Line", description="Ingredients of ONE portion. A ready-made sauce or dough can be a Prep Recipe item."),
		F("dish_cost", "Currency", "Dish Cost", read_only=1, no_copy=1, description="Worked out from the recipe and the ingredients' valuation rate."),
	],
))

DOCTYPES.append(dict(
	name="Prep Recipe", autoname="field:output_item", title_field="output_item", icon="fa fa-flask",
	search_fields="output_item", perms="master",
	fields=[
		F("output_item", "Link", "Output Item", options="Item", reqd=1, unique=1, in_list_view=1, description="The ready-made item (a sauce, a dough) that dishes use as an ingredient."),
		F("yield_qty", "Float", "Yield Quantity", reqd=1, default="1", in_list_view=1, description="How much of the output item this recipe makes."),
		F("lines", "Table", "Ingredients", options="Recipe Line", reqd=1),
	],
))

DOCTYPES.append(dict(
	name="Restaurant Table", autoname="format:RT-{#####}", title_field="table_name", icon="fa fa-th-large",
	search_fields="table_name,branch,section", perms="master",
	fields=[
		F("branch", "Link", "Branch", options="Restaurant Branch", reqd=1, in_list_view=1),
		F("table_name", "Data", "Table Name", reqd=1, in_list_view=1),
		F("section", "Data", "Section", in_list_view=1, description="For example Hall, Terrace, Family."),
		F("seats", "Int", "Seats", in_list_view=1),
		F("enabled", "Check", "Enabled", default="1", in_list_view=1),
	],
))

DOCTYPES.append(dict(
	name="Delivery Partner", autoname="field:partner_name", title_field="partner_name", icon="fa fa-motorcycle",
	search_fields="partner_name", perms="master",
	fields=[
		F("partner_name", "Data", "Partner Name", reqd=1, unique=1, in_list_view=1),
		F("commission_percent", "Percent", "Commission %", in_list_view=1, description="Type the percentage in your agreement. Reported, never posted."),
		F("enabled", "Check", "Enabled", default="1", in_list_view=1),
	],
))

DOCTYPES.append(dict(
	name="Restaurant Settings", single=True, perms="settings", icon="fa fa-cog",
	fields=[
		F("delivery_item", "Link", "Delivery Fee Invoice Item", options="Item", description="Needed to invoice a delivery fee."),
		F("void_needs_manager", "Check", "A Sent Dish Can Only Be Voided by a Manager", default="1"),
		F("kitchen_alert_minutes", "Int", "Mark a Kitchen Ticket Late After (minutes)", description="Empty or 0 = never marked late."),
		F("brand_name", "Data", "Screen Title", description="Shown at the top of the cashier and kitchen screens. Empty = LedgerX Restaurants."),
		F("receipt_footer", "Small Text", "Receipt Footer", description="Printed at the bottom of every receipt (opening hours, a thank-you, a page). Empty = a thank-you line."),
	],
))

# --------------------------------------------------------------------------- orders
DOCTYPES.append(dict(
	name="Restaurant Order Line", istable=True,
	fields=[
		F("menu_item", "Link", "Dish", options="Menu Item", reqd=1, in_list_view=1),
		F("item", "Link", "Invoice Item", options="Item", read_only=1),
		F("qty", "Float", "Quantity", default="1", reqd=1, in_list_view=1),
		F("rate", "Currency", "Rate", in_list_view=1),
		F("modifiers_text", "Small Text", "Changes", in_list_view=1),
		F("modifiers_data", "Long Text", "Changes Data", hidden=1, read_only=1),
		F("amount", "Currency", "Amount", read_only=1, in_list_view=1),
		F("note", "Data", "Note"),
		F("kitchen_status", "Select", "Kitchen Status", options=LINE_STATUS, default="Draft", read_only=1, in_list_view=1),
		F("station", "Link", "Kitchen Station", options="Kitchen Station", read_only=1),
		F("round_no", "Int", "Round", read_only=1),
		F("sent_on", "Datetime", "Sent On", read_only=1),
		F("ready_on", "Datetime", "Ready On", read_only=1),
		F("void_reason", "Data", "Void Reason", read_only=1),
	],
))

DOCTYPES.append(dict(
	name="Restaurant Order Payment", istable=True,
	fields=[
		F("mode_of_payment", "Link", "Mode of Payment", options="Mode of Payment", reqd=1, in_list_view=1),
		F("amount", "Currency", "Amount", reqd=1, in_list_view=1),
		F("reference", "Data", "Reference"),
	],
))

DOCTYPES.append(dict(
	name="Restaurant Order", autoname="format:RO-{YYYY}-{#####}", title_field="customer", icon="fa fa-file-text-o",
	search_fields="branch,dining_table,customer,phone", perms="order", no_copy_doc=True,
	fields=[
		F("branch", "Link", "Branch", options="Restaurant Branch", reqd=1, in_list_view=1, set_only_once=1),
		F("channel", "Select", "Channel", options=CHANNELS, default="Dine-in", reqd=1, in_list_view=1, set_only_once=1),
		F("status", "Select", "Status", options=ORDER_STATUS, default="Open", read_only=1, in_list_view=1),
		F("dining_table", "Link", "Table", options="Restaurant Table", in_list_view=1),
		C(),
		F("customer", "Link", "Customer", options="Customer", description="Empty = the branch's walk-in customer."),
		F("guests", "Int", "Guests"),
		F("opened_by", "Link", "Opened By", options="User", read_only=1, no_copy=1),
		F("split_from", "Link", "Split From", options="Restaurant Order", read_only=1, no_copy=1),
		S("Dishes", name="lines_section"),
		F("lines", "Table", "Dishes", options="Restaurant Order Line"),
		S("Totals", name="totals_section"),
		F("subtotal", "Currency", "Subtotal", read_only=1),
		F("discount", "Currency", "Discount"),
		F("delivery_fee", "Currency", "Delivery Fee"),
		C(),
		F("total", "Currency", "Total", read_only=1, in_list_view=1),
		F("invoice_total", "Currency", "Invoice Total", read_only=1, no_copy=1),
		F("tendered", "Currency", "Received", read_only=1),
		F("change_amount", "Currency", "Change", read_only=1),
		S("Payment", name="payment_section"),
		F("payments", "Table", "Payments", options="Restaurant Order Payment"),
		S("Delivery", name="delivery_section", depends_on="eval:doc.channel=='Delivery'"),
		F("phone", "Data", "Phone", options="Phone"),
		F("address", "Small Text", "Address"),
		F("driver", "Link", "Driver", options="User"),
		F("delivery_status", "Select", "Delivery Status", options=DELIVERY_STATUS),
		S("Delivery Application", name="aggregator_section", depends_on="eval:doc.channel=='Aggregator'"),
		F("partner", "Link", "Delivery Partner", options="Delivery Partner"),
		F("external_ref", "Data", "Application Order Number"),
		F("commission_amount", "Currency", "Commission", read_only=1),
		S("Closing", name="closing_section", collapsible=1),
		F("sales_invoice", "Link", "Sales Invoice", options="Sales Invoice", read_only=1, no_copy=1),
		F("stock_entry", "Link", "Stock Entry", options="Stock Entry", read_only=1, no_copy=1),
		F("stock_issued", "Check", "Ingredients Issued", read_only=1, no_copy=1),
		F("stock_note", "Small Text", "Stock Note", read_only=1, no_copy=1),
		F("closed_on", "Datetime", "Closed On", read_only=1, no_copy=1),
		F("closed_by", "Link", "Closed By", options="User", read_only=1, no_copy=1),
	],
))

EXTRA_STRINGS += [
	"Restaurant", "Cashier Screen", "Kitchen Screen", "Open Restaurant Orders", "Open Delivery Orders", "Paid Orders Without Stock Issue",
	"Restaurant Orders by Channel", "Restaurant Orders per Day", "Restaurant Sales per Week",
	"Sales by Branch", "Top Dishes", "Dish Margin", "Kitchen Times", "Aggregator Commission", "From Date", "To Date", "Orders", "Sales", "Discounts",
	"Average Ticket", "Quantity Sold", "Margin", "Margin %", "Date", "Average Minutes", "Longest Minutes", "Net After Commission", "Dish Cost Unknown",
]

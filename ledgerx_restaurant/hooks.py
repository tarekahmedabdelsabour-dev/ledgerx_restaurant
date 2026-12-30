from ledgerx_restaurant import __version__ as app_version  # noqa: F401

app_name = "ledgerx_restaurant"
app_title = "LedgerX Restaurants"
app_publisher = "LedgerX"
app_description = "Restaurants for LedgerX: menu and tables, cashier screen, kitchen display, recipes and stock, delivery and delivery applications, branch and group reports"
app_email = "hello@ledgerx.local"
app_license = "mit"

required_apps = ["erpnext"]

add_to_apps_screen = [
	{
		"name": "ledgerx_restaurant",
		"logo": "/assets/ledgerx_restaurant/icons/restaurant-app.svg",
		"title": "Restaurants",
		"route": "/desk/restaurant",
		"has_permission": "ledgerx_restaurant.install.check_app_permission",
	}
]

after_install = "ledgerx_restaurant.install.after_install"
after_migrate = "ledgerx_restaurant.install.after_migrate"

app_include_icons = ["/assets/ledgerx_restaurant/icons/module-icons.svg"]

permission_query_conditions = {"Restaurant Order": "ledgerx_restaurant.permissions.order_query"}
has_permission = {"Restaurant Order": "ledgerx_restaurant.permissions.order_has_permission"}

override_doctype_dashboards = {
	"Customer": "ledgerx_restaurant.overrides.customer",
	"Sales Invoice": "ledgerx_restaurant.overrides.sales_invoice",
	"Stock Entry": "ledgerx_restaurant.overrides.stock_entry",
	"Item": "ledgerx_restaurant.overrides.item",
	"Warehouse": "ledgerx_restaurant.overrides.warehouse",
}
ledgerx_scan_handlers = ["ledgerx_restaurant.scan.handle"]

# LedgerX Restaurants (ledgerx_restaurant) — design

## Intent
One module that runs a single small restaurant and grows, without changing the system, into a chain of
branches or a group of brands. Arabic first. Built on top of ERPNext v16 (which has no restaurant doctypes):
invoices, accounts, taxes, items and stock stay ERPNext's; this app adds the restaurant parts.

## Decisions (the owner's, 2026-12-28)
- Release 1 sales (floor, tables, orders, cashier); release 2 kitchen + recipes + stock; release 3 delivery,
  aggregator apps, branch/group reports. All three are built.
- Group structure: both single company with many branches, and one company per brand/branch. A branch always
  names its company, so both work with no mode switch.
- Cashier is our own touch screen (web page, wrappable as an APK later), not ERPNext POS.
- Cashier and kitchen are standalone web pages; set-up and reports live in the desk.
- Stock is issued once, when an order is closed, from the recipes (not per dish produced).

## Goals / non-goals / anti-goals
Goals: fast order taking on a tablet, a kitchen screen that updates live, correct invoices, ingredient
consumption and dish cost, per-branch and group reports, user access limited by branch.
Non-goals (v1): table-map drawing (tables are listed by section), reservations, loyalty, printed kitchen tickets,
aggregator APIs (their orders are typed in), commission accounting postings (commission is reported only),
split payment of one line, offline cashier.
Anti-goals: no seeded prices, taxes, menu items or tariffs; no second invoice/stock ledger beside ERPNext's;
a closed order never changes; a double click never makes two invoices.

## Data model (module "Restaurant")
- **Restaurant Branch**: branch_name, brand (text, optional), company, warehouse, cost_center, price_list,
  default_customer (walk-in customer the owner picks), taxes_template (Sales Taxes and Charges Template),
  pos_profile (optional), enabled.
- **Kitchen Station**: station_name (Grill, Cold, Drinks...).  **Menu Category**: category_name, station, sort, enabled.
- **Menu Item**: item_name, item (Link Item, the sellable dish), category, station (defaults from category), rate
  (default price; branch price list wins when it has the item), enabled, `modifiers` (child **Menu Modifier**:
  label, kind Add|Remove|Note, price, ingredient, qty), `recipe` (child **Recipe Line**: ingredient Item, qty, uom).
- **Prep Recipe**: output_item, yield_qty, lines (Recipe Line). A recipe ingredient that is the output of a Prep
  Recipe is expanded into its own ingredients (nested, cycle-safe, depth <= 5).
- **Restaurant Table**: branch, table_name, section, seats, enabled.  **Delivery Partner**: partner_name, commission_percent.
- **Restaurant Order** (RO-YYYY-#####): branch, channel (Dine-in|Takeaway|Delivery|Aggregator), table, guests,
  customer (defaults to branch walk-in), status (Open|Paid|Cancelled), lines (**Restaurant Order Line**: menu_item,
  item, qty, rate, modifiers_text, modifiers_data (hidden JSON), amount, note, kitchen_status
  Draft|New|Preparing|Ready|Served|Void, station, round, sent_on, ready_on), discount, subtotal, total,
  payments (**Restaurant Order Payment**: mode_of_payment, amount, reference), tendered, change,
  sales_invoice, stock_entry, closed_on, closed_by, split_from; delivery: phone, address, delivery_fee,
  driver (User), delivery_status (Pending|On The Way|Delivered|Failed); aggregator: partner, external_ref, commission_amount.

## Behaviour
1. **Taking an order**: a waiter opens an order on a table (one open order per table), adds menu items with
   modifiers; the price is the branch price list rate if present else the menu item rate, plus modifier prices.
   Lines are Draft until sent.
2. **Send to kitchen**: Draft lines become New with the next round number and are broadcast live to that branch's
   kitchen screens by station. Void of a sent line needs the Manager role and is recorded.
3. **Kitchen**: New -> Preparing -> Ready (cook), Ready -> Served (waiter). Screens show age of each ticket.
4. **Split**: selected lines move to a new open order on the same table (split_from set); each is paid on its own.
5. **Close and pay**: payments must cover the total (cash may be tendered above it; change is shown, not booked).
   Closing, under a row lock and only if no invoice exists: creates a submitted Sales Invoice (branch company,
   walk-in or chosen customer, taxes template, one row per line at its price, payments as POS payment rows),
   then one Stock Entry (Material Issue) from the branch warehouse for every ingredient the recipes call for.
   Add modifiers add their ingredient, Remove modifiers remove it. If stock is short, the sale still closes,
   the issue is skipped for that line and the order is flagged "stock not issued" for the manager to fix.
6. **Dish cost and margin** = sum(ingredient qty x valuation rate) from the recipe; report by dish.
7. **Delivery / aggregator**: delivery orders carry address, fee and driver; aggregator orders carry the partner and
   its reference; commission = total x partner percent is computed and reported, never posted.
8. **Reports** (desk): Sales by Branch (day, channel, brand), Top Dishes, Dish Margin, Kitchen Times,
   Aggregator Commission. Group view = no branch filter; a user with branch permissions sees only theirs.

## Access
Roles: Restaurant Admin, Manager, Cashier, Waiter, Kitchen. Branch limits use ERPNext User Permissions on
Restaurant Branch; every API call checks the branch. Kitchen role reads and updates line status only.

## Approaches considered
Cashier/kitchen as desk pages (rejected: desk chrome, hard to wrap as an APK) vs standalone web pages (chosen).
Stock by periodic count (rejected: cost only approximate) vs on-close issue (chosen) vs produce-then-sell (rejected).
Recipe via ERPNext BOM (rejected: BOM validations fit manufacturing, not a menu) vs own recipe lines (chosen).

## Left to the builder
Field names beyond the above, report layouts, Arabic wording, screen layout.

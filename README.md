# LedgerX Restaurants (`ledgerx_restaurant`)

Restaurants for ERPNext v16: from one small restaurant to a group of branches and brands.

- **Menu and tables:** categories, dishes with add-ons / removals, kitchen stations, tables by section, branches.
- **Cashier screen** (`/restaurant-pos`): open a table or a takeaway / delivery / delivery-application order, add dishes, send to the kitchen, split the bill, discount, pay. Closing creates a submitted Sales Invoice (POS payments) in the branch's company.
- **Kitchen screen** (`/kitchen-display`): tickets by station, Start / Ready / Served, late marker, a sound for new dishes.
- **Recipes and stock:** a recipe per dish (and prep recipes inside recipes), one Material Issue per order at close from the branch warehouse, dish cost and margin.
- **Delivery:** driver and status; delivery applications are typed in with their commission (reported, never posted).
- **Reports:** Sales by Branch, Top Dishes, Dish Margin, Kitchen Times, Aggregator Commission. A user limited to some branches (User Permission on *Restaurant Branch*) sees only those.

Nothing is seeded: no prices, taxes or menu. Taxes come from the Sales Taxes template you pick on each branch.

## Install

```
bench get-app https://github.com/tarekahmedabdelsabour-dev/ledgerx_restaurant
bench --site <site> install-app ledgerx_restaurant
bench --site <site> migrate
```

Roles: Restaurant Admin, Manager, Cashier, Waiter, Kitchen. See `docs/GUIDE_AR.md` for the set-up steps (Arabic).

## Develop

`tools/gen.py` (doctypes + Arabic), `tools/gen_desk.py` (workspace, sidebar, icons), `tools/gen_reports.py` (reports).
`python3 -m pytest` runs the pure-rule tests, the static guards and a Chromium test of both screens (skipped without Playwright).

# A simpler kitchen workspace

The desktop layout takes inspiration from [Mealie's recipe and meal-planning
interface](https://github.com/mealie-recipes/mealie). Kitchen Coordinator keeps
its own React components, FastAPI endpoints, and household permissions.

## Four everyday sections

- **Today:** three visible meals, dish names, people, dietary rules, and serving times.
- **Weekly plan:** the saved week and optional seasonal menu suggestions.
- **Pantry:** measured household balances, unknown quantities, and last checks.
- **Groceries:** shared shortages after allocating stock and on-time orders.

These appear in the left sidebar on desktop and a compact navigation row on
phones. **More kitchen tools** keeps the full meal calendar, food preferences,
extended cook schedule, purchases/deliveries, and Start here reachable.
Party approvals and completion remain within the relevant meal.

## Breakfast, lunch, or dinner

Use the three meal buttons on Today or in meal details. The date stays selected
when switching slots. Household members see a searchable dish picker before
the ingredient detail. Select up to three dishes and **Send dish request to
cook**. This sends preferences; it does not replace the confirmed menu.

Default times remain breakfast at 8 AM, lunch at 1 PM, and dinner at 7 PM.
Existing explicit serving times are preserved. The cook still saves menus,
and FastAPI checks mandatory dietary rules and calculates all quantities.

## Cook notifications

The header bell and desktop **Dish requests** link show unread requests for the
active household. They refresh on focus, after changes made in the same app,
and every 20 seconds while the page is visible. These are in-app notifications,
not email or operating-system push notifications.

Select **Review breakfast request** to mark that displayed request read and
open its exact meal. **Use requested dishes → Save menu** confirms the cook's
choice. Reading an alert does not change the menu, stock, groceries, or party
approval. A notification failure shows Retry; manual meal tools remain usable.

Read state is persisted per cook. A changed request becomes unread again;
retries of an identical request do not create duplicates. A stale read action
cannot consume a newer request. Clearing choices produces a withdrawal notice;
skipped, completed, and zero-portion meals do not clutter the inbox.

The inbox covers 31 days from household today (or the displayed demo scenario
start). It uses the existing shared meal calculation. Its cook-only read/seen
endpoints recheck the current household assignment; changing the household
clears the previous household's displayed inbox. Migration `e7a19d43b620` adds
request revisions and a separate per-user read receipt, not another meal plan.

## Short demo

1. **Try demo → Household → Today → Breakfast.** Search for poha, select it,
   and send the request. A saved breakfast menu remains until the cook changes it.
2. Switch to **Cook**, open the header bell, and review the breakfast request.
3. Use the requested dishes and save the menu. Return to Household to see it.
4. **Pantry** shows physical balances; **Groceries** shows planned shortages.
   The existing Saturday walkthrough still demonstrates rice purchases changing
   from 250 g to 100 g when additional guests change from eight to six.

Use a separate demo session for this breakfast tour if you need the Saturday
grocery totals untouched. Poha has its own ingredients, and menu changes can
affect shared pantry and delivery allocation.

# The focused Kitchen Coordinator MVP

Household: **Home · Calendar · My Cook · Settings**. Cook: **Cooking plan · Groceries**.

Both roles open today's meals using the server's household-local date.
A Today/Tomorrow switch, date picker and previous/next controls keep all three
meal slots together. Names, portions, times and dietary needs are read from the
same backend meal records. Demo dates are explicit links, not a global fake clock.

Choose a dish, then confirm the meal. The cook receives the saved menu and a
persistent household update; there is no second menu-save step. Unchosen meals
say who needs to act. Eating out and prepared meals have distinct text labels.
The single household assistant supports message, clarification, review and
confirmation. Provider failure leaves manual dish selection usable.

Settings reuses the existing food preference forms and shows household members
and connected cooks. Versioned meal-time defaults affect meals without a saved
time; existing saved times are preserved. Shopping responsibility describes who
shops externally and does not change purchase permissions. Meal-specific guests,
absences and dietary needs are inside each meal. Calendar offers monthly dates,
daily summaries and meal-specific events, plus the existing weekly planner.
Home's on-demand dish ideas use the relevant meal context and server-validated
recipe IDs; selecting an idea uses the same confirmation endpoint as manual selection.

Pantry, inventory and recipe administration are not navigation tabs. Grocery
requirements use the existing backend allocation. Purchase/receipt tools load
only when their disclosure is opened in Groceries. My Cook shows approvals,
purchase history and party estimates. No physical stock is changed by opening
or refreshing a list. Leave/replacement requests and assignment management have
no existing model or authorized workflow, so no nonfunctional controls are shown.

Mark as prepared derives estimated ingredient usage from the saved menu and
headcount. Its backend operation is idempotent, rejects stale plans, and keeps
unmeasured stock unknown. Advanced strict completion remains available by API.

See the [two-minute walkthrough](reviewer-walkthrough.md) and
[permission details](authorization.md).

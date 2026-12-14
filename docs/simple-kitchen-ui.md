# The focused Kitchen Coordinator MVP

Household: **Home · Calendar · My Cook · Settings**. Cook: **Home / Upcoming / Groceries / Requests / Settings**.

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
time; existing saved times are preserved. Shopping responsibility selects who confirms an external purchase after approval.
The server rechecks that assignment; the cook still records receipts. Meal-specific guests,
absences and dietary needs are inside each meal. Calendar offers monthly dates,
daily summaries and meal-specific events, plus the existing weekly planner.
Home's on-demand dish ideas use the relevant meal context and server-validated
recipe IDs; selecting an idea uses the same confirmation endpoint as manual selection.

Pantry, inventory and recipe administration are not navigation tabs. Grocery
requirements use the existing backend allocation. Cook Groceries shows priced requests, approval status, the assigned purchaser,
actual purchase costs and quick receipts. Party purchase and advanced delivery
corrections remain inside a disclosure. My Cook shows approvals,
purchase history and party estimates. No physical stock is changed by opening
or refreshing a list. Leave/replacement requests and assignment management have
no existing model or authorized workflow, so no nonfunctional controls are shown.

Start cooking persists a status on the existing meal; the household sees it too.
Meal ingredient checks offer Available, Partial / quantity, and Missing. Available
is an unmeasured check for only this meal; the UI explicitly explains that it
replaces an old measured balance with unknown and promises no leftover stock.
Partial records the total usable measured balance, never an addition. Missing
records a confirmed zero. Changed requirements invalidate meal-only coverage.

Mark completed derives estimated ingredient usage from the saved menu and
headcount. Its backend operation is idempotent, rejects stale plans, and keeps
unmeasured stock unknown. Advanced strict completion remains available by API. Recipe instructions are
shown only when supplied; the current catalog has quantities and preparation
estimates but no step-by-step instruction field.

See the [two-minute walkthrough](reviewer-walkthrough.md) and
[permission details](authorization.md).

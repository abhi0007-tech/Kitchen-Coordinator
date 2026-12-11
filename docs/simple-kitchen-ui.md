# The focused Kitchen Coordinator MVP

Household: **Home · Meal plan · Settings**. Cook: **Cooking plan · Groceries**.

Household Home opens tomorrow's meals using the server's household-local date.
Cook Home opens today. A date picker and previous/next controls keep all three
meal slots together. Names, portions, times and dietary needs are read from the
same backend meal records. Demo dates are explicit links, not a global fake clock.

Choose a dish, then confirm the meal. The cook receives the saved menu and a
persistent household update; there is no second menu-save step. Unchosen meals
say who needs to act. Eating out and prepared meals have distinct text labels.
The single household assistant supports message, clarification, review and
confirmation. Provider failure leaves manual dish selection usable.

Settings reuses the existing food preference forms. Meal-specific guests,
absences and dietary needs are inside each meal. The weekly view allows the
household to request, edit and confirm an Indian seasonal suggestion.

Pantry, inventory, recipe administration and purchase/approval screens are not
imported or registered by App.jsx. Their modules and backend APIs remain intact.
Grocery requirements are read-only in the cook's UI and use the existing backend
allocation. No physical stock is changed by opening or refreshing that list.

Mark as prepared derives estimated ingredient usage from the saved menu and
headcount. Its backend operation is idempotent, rejects stale plans, and keeps
unmeasured stock unknown. Advanced strict completion remains available by API.

See the [two-minute walkthrough](reviewer-walkthrough.md) and
[permission details](authorization.md).

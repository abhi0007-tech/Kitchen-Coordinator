"""Existing household permissions, shared by HTTP handlers and AI proposals."""
from types import MappingProxyType

BOTH = frozenset({'household', 'cook'})
HOUSEHOLD = frozenset({'household'})
COOK = frozenset({'cook'})

ACTION_ROLES = MappingProxyType({
    'read': BOTH,
    'preferences.read': BOTH, 'preferences.write': HOUSEHOLD,
    'meals.read': BOTH, 'meals.write': HOUSEHOLD, 'meals.complete': COOK,
    'schedule.read': BOTH, 'recipes.read': BOTH, 'menus.write': COOK,
    'menus.confirm': HOUSEHOLD, 'menus.plan': BOTH,
    'requests.read': COOK, 'requests.seen': COOK,
    'pantry.read': BOTH, 'pantry.write': COOK,
    'groceries.read': BOTH, 'orders.read': BOTH, 'orders.write': COOK,
    'party.read': BOTH, 'party.plan': COOK, 'party.submit': COOK,
    'party.budget': HOUSEHOLD, 'party.approve': HOUSEHOLD,
    'spending.read': BOTH, 'spending.write': HOUSEHOLD,
    'purchases.read': BOTH, 'purchases.write': COOK,
    # Recording additionally checks the household's current assigned purchaser.
    'purchases.record': BOTH, 'purchases.approve': HOUSEHOLD,
    # The manual delivery form has always allowed both roles.
    'receipts.write': BOTH,
    'assistant.use': BOTH, 'assistant.draft': BOTH, 'assistant.pantry': COOK,
    # There is no established grant/revoke API or role-management policy.
    'assignments.manage': frozenset(),
})


def can_perform(role, action):
    """Unknown roles and actions never grant access."""
    return role in ACTION_ROLES.get(action, frozenset())


def changes_data(action):
    return action != 'read' and not action.endswith('.read') and action != 'assistant.use'

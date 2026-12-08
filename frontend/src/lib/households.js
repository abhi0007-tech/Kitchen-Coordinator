// Stored selection is only a convenience; the server's current list is authoritative.
export function initialHouseholdId(user, rememberedId) {
  if (rememberedId !== null && rememberedId !== undefined) {
    return user.households.find((home) => String(home.id) === String(rememberedId))?.id ?? null;
  }
  if (user.households.length === 1) return user.households[0].id;
  if (user.households.some((home) => home.role === 'cook')) return null;
  return user.households[0]?.id ?? null;
}

export function readHouseholdSelection(userId) {
  try { return window.sessionStorage.getItem(`kitchen-household:${userId}`); }
  catch { return null; }
}

export function rememberHousehold(userId, householdId) {
  // Preserve an explicit empty selection instead of silently choosing another home.
  try { window.sessionStorage.setItem(`kitchen-household:${userId}`, householdId === null ? 'none' : String(householdId)); }
  catch { /* Session storage can be disabled; server authorization still applies. */ }
}

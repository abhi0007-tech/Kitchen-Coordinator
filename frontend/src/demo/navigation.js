// Scenario shortcuts apply only to households created by the demo endpoint.
export function initialMealSelection(household) {
  return household?.demo ? { date: household.demo.saturday, slot: 'dinner' } : null;
}

export function initialGroceryWindow(household) {
  return household?.demo ? { start: household.demo.friday, end: household.demo.saturday } : null;
}

export function initialScheduleDate(household) {
  return household.demo?.friday || '';
}

export function requestDateHint(household) {
  return household.demo
    ? 'Demo relative dates use the Thursday before the displayed Friday/Saturday scenario.'
    : "Relative dates use the household's actual today, not a calendar preview date.";
}

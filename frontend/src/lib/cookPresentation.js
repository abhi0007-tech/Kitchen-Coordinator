// Labels only; never recompute demand or allocate stock in the browser.
export function ingredientState(item) {
  if (item.unit_review) return 'Review units';
  if (item.needs_recheck) return 'Needs recheck';
  const checked = Number(item.meal_coverage) > 0;
  if (item.needs_check && !checked) return 'Needs checking';
  if (Number(item.stock_covered) + Number(item.meal_coverage) >= Number(item.total_needed)) return 'Available';
  return Number(item.stock_covered) > 0 || checked ? 'Partial' : 'Missing';
}

export function purchaseState(purchase, orders) {
  const lines = orders.filter((o) => o.purchase_id === purchase.id);
  if (purchase.committed_at) return lines.length && lines.every((o) => Number(o.outstanding_quantity) === 0 && Number(o.received_quantity) > 0 && Number(o.cancelled_quantity) === 0) ? 'Received' : 'Purchased';
  return purchase.approval_required.length ? 'Pending approval' : 'Approved to record';
}

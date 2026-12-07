export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

export function ruleTiming(rule) {
  const when = rule.schedule === 'weekdays' ? rule.weekdays.map((day) => DAYS[day]).join(', ') : rule.schedule === 'date' ? rule.applies_on : 'Every day';
  return `${when} · ${rule.meal_slots.join(', ')}${rule.category === 'weekly_target' ? ` · ${rule.weekly_count} per week` : ''}`;
}

export function RuleList({ rules, onEdit, onDelete, busy = false }) {
  return rules.length ? <ul className="rule-list">{rules.map((rule) => <li key={rule.id}>
    <div className="rule-meta"><span className={`badge ${rule.strictness}`}>{rule.strictness === 'target' ? 'Weekly target' : rule.strictness}</span><span className="hint">{rule.category === 'grocery' ? 'Grocery choice' : rule.category === 'dietary' ? 'Dietary rule' : 'Meal target'}</span></div>
    <p className="rule-description">{rule.description}</p><p className="hint">{ruleTiming(rule)}</p>{rule.required_tags?.length > 0 && <p className="hint">Checks: {rule.required_tags.join(', ').replaceAll('_', ' ')}</p>}
    {onEdit && <div className="button-row"><button className="text-button" disabled={busy} onClick={() => onEdit(rule)}>Edit</button><button className="text-button danger" disabled={busy} onClick={() => onDelete(rule)}>Remove</button></div>}
  </li>)}</ul> : <p className="muted">No food rules added for this selection.</p>;
}

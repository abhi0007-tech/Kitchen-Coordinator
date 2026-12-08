export default function HouseholdSwitcher({ households, householdId, onChange }) {
  if (!households.length) return null;
  return <label className="household-switcher">Active household
    <select value={householdId ?? ''} onChange={(event) => onChange(Number(event.target.value))}>
      <option value="" disabled>Choose a household</option>
      {households.map((home) => <option key={home.id} value={home.id}>{home.name} · {home.role === 'cook' ? 'Cook' : 'Household'}</option>)}
    </select>
  </label>;
}

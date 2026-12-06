export const DIETARY_CHECKS = [
  ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'], ['gluten_free', 'Gluten-free'],
  ['dairy_free', 'Dairy-free'], ['nut_free', 'Nut-free'],
];

export default function DietaryChecks({ value = [], onChange }) {
  return <fieldset className="dietary-checks"><legend>Dietary checks</legend>
    <p className="hint">Choose the recipe tags to require. Simple existing descriptions such as “Vegetarian” are also recognized.</p>
    <div className="button-row">{DIETARY_CHECKS.map(([tag, label]) => <label className="checkbox" key={tag}>
      <input type="checkbox" checked={value.includes(tag)} onChange={(event) => onChange(event.target.checked ? [...value, tag] : value.filter((item) => item !== tag))} />{label}
    </label>)}</div>
  </fieldset>;
}

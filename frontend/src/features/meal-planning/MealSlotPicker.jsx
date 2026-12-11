import KitchenIcon from '../../components/KitchenIcon.jsx';
import { mealTitle } from '../../lib/mealPresentation.js';

export default function MealSlotPicker({ selected, onSelect, disabled = false }) {
  return <nav className="meal-slot-picker" aria-label="Choose a meal">{['breakfast', 'lunch', 'dinner'].map((slot) => <button key={slot} disabled={disabled} type="button" aria-pressed={selected ? selected === slot : undefined} onClick={() => onSelect(slot)}><KitchenIcon name={slot} /><span>{mealTitle(slot)}</span></button>)}</nav>;
}

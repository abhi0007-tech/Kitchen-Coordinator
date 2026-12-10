// Presentation only: servings, ingredients, conflicts, and times come from FastAPI.
export const mealTitle = (slot) => slot.charAt(0).toUpperCase() + slot.slice(1);

export function mealPresentation(meal) {
  const noCooking = meal.skipped || meal.portions === 0;
  const absent = new Set(meal.absent_diner_ids);
  const eatingOut = !meal.skipped && meal.portions === 0 && meal.guest_count === 0 &&
    meal.usual_diners.length > 0 && meal.usual_diners.every((person) => absent.has(person.id));
  const pending = !noCooking && meal.menu.length === 0;
  const rules = [meal.dietary_rule, ...(meal.dietary_tags || []).map((tag) => tag.replaceAll('_', ' ')),
    ...meal.applicable_rules.filter((rule) => rule.category === 'dietary' && rule.strictness === 'required').flatMap((rule) => [rule.description, ...(rule.required_tags || []).map((tag) => tag.replaceAll('_', ' '))])];
  const dietary = [...new Set(rules.filter(Boolean).map((rule) => /^vegetarian$/i.test(rule) ? 'Vegetarian only' : rule))];
  return {
    noCooking, eatingOut, pending, dietary,
    title: noCooking ? eatingOut ? 'Eating out' : 'No meal needed' : pending ? 'Menu pending' : meal.menu.map((dish) => dish.name).join(' and '),
    status: meal.completed_at ? 'Completed' : noCooking ? 'No cooking needed' : pending ? 'Menu pending' : meal.needs_review ? 'Needs review' : 'Menu planned',
    // The confirmed server total already includes guests; this is its breakdown.
    breakdown: !noCooking && meal.guest_count > 0 ? `${meal.portions - meal.guest_count} household members + ${meal.guest_count} guests` : '',
  };
}

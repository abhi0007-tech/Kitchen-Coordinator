export default function DemoAssistantExamples({ household, busy, onSelect }) {
  if (!household.demo || household.role !== 'household') return null;
  return <div className="button-row">
    <button type="button" disabled={busy} onClick={() => onSelect('Eight guests will join all four household members for a vegetarian Saturday dinner at 7 PM, budget ₹3,000. Suggest dal tadka and jeera rice.')}>Use Saturday example</button>
    <button type="button" disabled={busy} onClick={() => onSelect('Eight people for Saturday dinner.')}>Try a clarification</button>
  </div>;
}

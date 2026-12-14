import { useEffect, useState } from 'react';

import { newKey } from '../../lib/id.js';
import { rupees } from '../../lib/format.js';
import { SavedMenu } from '../recipes/SavedMenu.jsx';
import { api } from '../../lib/api.js';
import DietaryChecks from '../../components/DietaryChecks.jsx';
import DemoAssistantExamples from '../../demo/DemoAssistantExamples.jsx';
import { requestDateHint } from '../../demo/navigation.js';

const balance = (row, unit) => row?.state === 'confirmed' ? `${row.quantity} ${unit}` : 'Unknown';
const namesOut = (meal) => meal.usual_diners.filter((d) => meal.absent_diner_ids.includes(d.id)).map((d) => d.name).join(', ') || 'Nobody';

export default function AssistantPanel({ household, context, onApplied, compact = false, initialMessage = '', allowMenuEdits = false }) {
  const [config, setConfig] = useState(null), [pending, setPending] = useState([]);
  const [message, setMessage] = useState(initialMessage), [key, setKey] = useState(newKey);
  const [draft, setDraft] = useState(null), [reply, setReply] = useState(''), [replyKey, setReplyKey] = useState(newKey);
  const [editing, setEditing] = useState(null), [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('');
  const base = `/households/${household.id}/assistant`;
  function beginEdit() {
    const intent = structuredClone(draft.intent);
    const names = new Map(draft.preview.meals.flatMap((meal) => meal.after.menu).map((r) => [r.id, r.name]));
    intent.menus = intent.menus.map((menu) => menu.recipe_ids.length ? {
      ...menu, recipe_names: menu.recipe_ids.map((id) => names.get(id)), recipe_ids: [],
    } : menu);
    setEditing(intent);
  }
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([api(base + '/config', { signal: controller.signal }), api(base + '/drafts', { signal: controller.signal })])
      .then(([settings, drafts]) => { setConfig(settings); setPending(drafts); })
      .catch((e) => { if (e.name !== 'AbortError') setError(e.message); });
    return () => controller.abort();
  }, [base]);
  async function action(path, body, method = 'POST') {
    setBusy(true); setError(''); setNotice('');
    try {
      const result = await api(base + path, { method, body }); setDraft(result); setEditing(null);
      if (result.status === 'confirmed') { setNotice(result.preview.menus?.some((menu) => !menu.apply) ? 'Request confirmed. Suggested dishes still need the cook to save the menu.' : 'Changes confirmed and saved. Both roles will see the updated kitchen plan.'); onApplied(); }
      if (result.status === 'discarded') setNotice('Draft discarded. Saved kitchen data was not changed.');
      return result;
    } catch (e) { setError(e.message); if (e.detail?.current) { setDraft(e.detail.current); setEditing(null); } return null; }
    finally { setBusy(false); }
  }
  async function submit(e) {
    e.preventDefault();
    await action('/drafts', { client_key: key, message, context });
  }
  async function respond(e) {
    e.preventDefault();
    const result = await action(`/drafts/${draft.id}/reply`, { version: draft.version, client_key: replyKey, message: reply });
    if (result) { setReply(''); setReplyKey(newKey()); }
  }
  function startNew() { setDraft(null); setEditing(null); setMessage(''); setKey(newKey()); setError(''); setNotice(''); }
  return <section className="panel assistant-panel" aria-labelledby="assistant-title">
    <div className="section-heading"><div><p className="eyebrow">Message · review · confirm</p><h3 id="assistant-title">{compact ? "Ask your kitchen assistant" : "Kitchen assistant"}</h3></div>{draft && <button disabled={busy} onClick={startNew}>New request</button>}</div>
    <ol className="assistant-steps" aria-label="Request steps"><li>1 · Write</li><li>2 · Review</li><li>3 · Confirm</li></ol>
    {!compact && <p className="hint">Review means check before saving: the assistant proposes changes; it has not changed your calendar or pantry. Confirm saves the displayed changes. {context.meal_date && `Selected meal: ${context.meal_date} ${context.slot || ''}.`}</p>}
    {compact && <p className="hint">Tell us about guests, dietary needs, or dishes you would like. Review the plan before confirming.</p>}
    {!compact && <details><summary>Where AI helps</summary><p className="hint">The server-side LLM reads messages, suggests dishes from our recipes, and interprets pantry observations. FastAPI checks access and food rules and calculates people, quantities, cooking times, and groceries. Nothing is saved until you confirm. Demo responses are labelled when they use offline examples.</p></details>}
    <details><summary>How dates and requests work</summary><p className="hint">Dates use {household.timezone}. {requestDateHint(household)} The review shows what is saved now and what will change. You can edit it, save it, or discard it.</p></details>
    {!draft && <DemoAssistantExamples household={household} busy={busy} onSelect={(value) => { setMessage(value); setKey(newKey()); }} />}
    {config && !config.available && <p className="review-message">The assistant is not configured. You can still choose meals using the dish buttons above.</p>}
    {config?.mode === 'demo' && <p className="badge review">Offline demo responses</p>}
    {error && <p className="error" role="alert">{error}<span className="hint">{compact ? 'Your saved meals are unchanged. You can still choose dishes manually above.' : `You can still use the manual ${context.surface === 'pantry' ? 'pantry checks' : 'meal form'} on this screen.`}</span></p>}{notice && <p className="success" role="status">{notice}</p>}
    {!draft && <><form onSubmit={submit}><fieldset disabled={busy || config?.available === false}><label>Your request<textarea required maxLength={4000} rows={3} value={message} onChange={(e) => { setMessage(e.target.value); setKey(newKey()); }} placeholder={compact ? "Tomorrow we have six guests. Keep dinner vegetarian and suggest something special." : household.role === 'household' ? 'Rahul and I are out Friday dinner. Add 8 guests Saturday at 7 PM, vegetarian, budget ₹3,000.' : context.surface === 'pantry' ? 'I checked the container and there is 500 g of rice left.' : 'Suggest a vegetarian menu for this dinner.'} /></label><button className="primary">{busy ? 'Preparing draft…' : 'Review request'}</button></fieldset></form>
      {pending.length > 0 && <details><summary>Resume a saved private draft</summary><ul>{pending.map((row) => <li key={row.id}><button disabled={busy} onClick={() => action(`/drafts/${row.id}`, undefined, 'GET')}>{row.context.meal_date || 'Kitchen request'} · {row.context.slot || row.context.surface} · {row.status}</button></li>)}</ul></details>}
    </>}
    {draft && <>
      {!compact && <p className="hint">Draft date: {draft.anchor_date} · {draft.mode === 'stub' || draft.mode === 'demo' ? 'Demo model' : 'Assistant proposal'} · {({ preview: 'Ready for your review', clarifying: 'One detail needed', confirmed: 'Saved', discarded: 'Discarded' })[draft.status] || draft.status}</p>}
      <details><summary>Conversation</summary><ul>{draft.messages.map((m, i) => <li key={i}><strong>{m.role === 'user' ? 'You' : 'Assistant'}:</strong> {m.content}</li>)}</ul></details>
      {draft.question && <p className="review-message" role="status"><strong>{draft.question}</strong><span className="hint">Answer this question to see the proposed changes. Nothing has been saved. To cancel, use Discard draft.</span></p>}
      {draft.preview.current_meals && <details open><summary>Updated saved meals</summary><ul>{draft.preview.current_meals.map((meal) => <li key={`${meal.meal_date}-${meal.slot}`}>{meal.meal_date} {meal.slot}: {meal.portions} diners · {meal.serving_time?.slice(0, 5) || 'Time needed'} · {meal.menu.map((r) => r.name).join(', ') || 'Choose dishes'} · {meal.dietary_rule || 'No meal-specific rule'}</li>)}</ul></details>}
      {draft.status === 'preview' && <DraftPreview draft={draft} compact={compact} />}
      {['preview', 'clarifying'].includes(draft.status) && <>
        {!editing && <form onSubmit={respond}><fieldset disabled={busy}><label>{draft.status === 'clarifying' ? 'Your answer' : 'Adjust this request'}<input required maxLength={4000} value={reply} onChange={(e) => { setReply(e.target.value); setReplyKey(newKey()); }} placeholder={draft.status === 'clarifying' ? 'Answer the question above' : 'e.g. make it 6 additional guests'} /></label><button>{busy ? 'Preparing…' : draft.status === 'clarifying' ? 'Answer & review' : 'Update draft'}</button></fieldset></form>}
        {editing ? <IntentEditor menusOnly={compact && allowMenuEdits} intent={editing} setIntent={setEditing} draft={draft} busy={busy} onCancel={() => setEditing(null)} onSave={() => action(`/drafts/${draft.id}`, { version: draft.version, intent: editing }, 'PATCH')} /> : <div className="button-row assistant-actions">
          {draft.status === 'preview' && <button className="primary" disabled={busy} onClick={() => action(`/drafts/${draft.id}/confirm`, { version: draft.version })}>Confirm displayed changes</button>}
          {(!compact || allowMenuEdits && draft.intent.menus.length > 0) && <button disabled={busy} onClick={beginEdit}>{compact ? 'Edit dishes' : 'Edit proposed values'}</button>}
          <button disabled={busy} onClick={() => action(`/drafts/${draft.id}/discard`, { version: draft.version })}>Discard draft</button>
        </div>}
      </>}
    </>}
  </section>;
}

function Values({ rows }) {
  return <div className="draft-values"><div className="draft-value-heading"><strong>Field</strong><strong>Existing</strong><strong>Proposed</strong></div>{rows.map(([label, before, after]) => <div key={label}><span>{label}</span><span>{before ?? 'Not set'}</span><strong>{after ?? 'Not set'}</strong></div>)}</div>;
}

function DraftPreview({ draft, compact = false }) {
  const preview = draft.preview;
  return <div className="draft-preview">
    <h4>Review all changes together</h4>
    {preview.meals.map(({ date, slot, before, after, budget_before, budget_after }) => <article className="draft-card" key={`${date}-${slot}`}>
      <h4>{date} · {slot} · {preview.timezone}</h4>
      <p className="preview-headline">{after.portions} diners · {after.serving_time?.slice(0, 5) || 'Time not set'}{after.dietary_rule ? ` · ${after.dietary_rule}` : ''}</p>
      <Values rows={[
        ['Portions', before.portions, after.portions], ['Eating out', namesOut(before), namesOut(after)],
        ['Additional guests', before.guest_count, after.guest_count], ['Serving time', before.serving_time?.slice(0, 5), after.serving_time?.slice(0, 5)],
        ['Skipped', before.skipped ? 'Yes' : 'No', after.skipped ? 'Yes' : 'No'],
        ['Party', before.is_party ? 'Yes' : 'No', after.is_party ? 'Yes' : 'No'],
        ['Meal dietary rule', before.dietary_rule || 'None', after.dietary_rule || 'None'],
        ['Dietary checks', before.dietary_tags.join(', ') || 'None', after.dietary_tags.join(', ') || 'None'],
        ['Menu', before.menu.map((r) => r.name).join(', ') || 'Choose dishes', after.menu.map((r) => r.name).join(', ') || 'Choose dishes'],
        ['Party budget', budget_before === null ? null : rupees(Number(budget_before).toFixed(2)), budget_after === null ? null : rupees(Number(budget_after).toFixed(2))],
      ].filter(([label, before, after]) => label === 'Portions' || before !== after)} />
      {!compact && <details><summary>Scaled ingredients & estimated schedule</summary><SavedMenu meal={after} /></details>}
    </article>)}
    {preview.menus.map((menu, i) => <div className="review-message" key={i}><strong>{menu.date} {menu.slot} · {menu.apply ? 'Proposed menu / substitution' : 'Read-only menu suggestion — cook must save'}</strong><p>{menu.reason}</p>{!menu.apply && <SavedMenu meal={{ ...preview.meals.find((m) => m.date === menu.date && m.slot === menu.slot)?.after, ...menu.suggested }} />}</div>)}
    {preview.pantry.map((row) => <article className="draft-card" key={`${row.ingredient}-${row.unit}`}><h4>{row.ingredient}</h4><Values rows={[[`Physical balance (${row.unit})`, balance(row.before, row.unit), balance(row.after, row.unit)]]} /><p className="hint">A measured check replaces the balance. A delivery adds only the quantity actually received.</p></article>)}
    {preview.coverage.map((row) => {
      const previous = preview.groceries_before.coverage_checks.find((c) => c.meal_date === row.date && c.slot === row.slot && c.ingredient_key === row.ingredient && c.unit === row.unit);
      return <article className="draft-card" key={`${row.date}-${row.slot}-${row.ingredient}`}><h4>{row.ingredient} · {row.date} {row.slot}</h4><Values rows={[[`Meal-only coverage (${row.unit})`, previous ? `${previous.quantity} · ${previous.status.replaceAll('_', ' ')}` : 'Not confirmed', row.quantity]]} /><p className="review-message">This confirms only the current meal requirement. It does not measure stock or promise any leftovers. Increased attendance or a changed recipe requires rechecking.</p></article>;
    })}
    {preview.receipts.map((row) => <article className="draft-card" key={row.before.id}><h4>Receive existing order #{row.before.id} · {row.before.ingredient_key}</h4><Values rows={[[`Received (${row.before.unit})`, row.before.received_quantity, row.after.received_quantity], [`Still expected (${row.before.unit})`, row.before.outstanding_quantity, row.after.outstanding_quantity]]} /></article>)}
    {preview.party_reviews.map((party) => <div className="review-message" key={party.meal_id}><strong>Party review: {party.status.replaceAll('_', ' ')}</strong><p>Budget {rupees(party.snapshot.budget)} · Known estimate {rupees(party.estimated_cost)}. This draft does not approve spending.</p>{party.missing_prices.length > 0 && <p>Missing prices: {party.missing_prices.join(', ')}. These remain unknown; continue in Party review after saving.</p>}</div>)}
    {!compact && <details><summary>Grocery coverage after these changes</summary><ul>{preview.groceries_after.items.map((item) => <li key={`${item.ingredient_key}-${item.unit}`}><strong>{item.ingredient}</strong>: {item.total_needed} {item.unit} needed · {item.stock_covered} measured stock · {item.meal_coverage} meal-only coverage · {item.orders_covered} incoming · {item.remaining_to_buy} to buy{item.needs_check ? ' · Exact balance needs checking' : ''}{item.needs_recheck ? ' · Meal coverage needs rechecking' : ''}</li>)}</ul></details>}
    {preview.notes.length > 0 && <ul className="hint">{preview.notes.map((note, i) => <li key={i}>{note}</li>)}</ul>}
  </div>;
}

function IntentEditor({ intent, setIntent, draft, busy, onSave, onCancel, menusOnly = false }) {
  function change(field, index, name, value) { setIntent((state) => ({ ...state, [field]: state[field].map((row, i) => i === index ? { ...row, [name]: value } : row), question: null })); }
  function remove(field, index) { setIntent((state) => ({ ...state, [field]: state[field].filter((_, i) => i !== index), question: null })); }
  return <form className="draft-editor" onSubmit={(e) => { e.preventDefault(); onSave(); }}><fieldset disabled={busy}><legend>Edit this draft</legend>
    {(menusOnly ? [] : intent.meals).map((meal, i) => <div className="draft-card" key={i}><h4>Calendar change</h4><div className="form-grid"><label>Date words or YYYY-MM-DD<input required value={meal.date_text} onChange={(e) => change('meals', i, 'date_text', e.target.value)} /></label><label>Meal slot<select value={meal.slot || ''} onChange={(e) => change('meals', i, 'slot', e.target.value || null)}><option value="">Use selected slot</option>{['breakfast', 'lunch', 'dinner'].map((slot) => <option key={slot}>{slot}</option>)}</select></label></div>
      <div className="form-grid"><label>Diner / guest number<input type="number" min="0" step="1" value={meal.count ?? ''} onChange={(e) => change('meals', i, 'count', e.target.value === '' ? null : Number(e.target.value))} /></label><label>Number means<select value={meal.count_kind || ''} onChange={(e) => change('meals', i, 'count_kind', e.target.value || null)}><option value="">Keep attendance count</option><option value="total">Total diners</option><option value="additional">Guests in addition to household members</option><option value="ambiguous">Ask me</option></select></label></div>
      <fieldset><legend>Mark eating out</legend>{[...new Set(['I', ...draft.diners.map((d) => d.name), ...meal.absent_names])].map((name) => <label className="checkbox" key={name}><input type="checkbox" checked={meal.absent_names.includes(name)} onChange={(e) => change('meals', i, 'absent_names', e.target.checked ? [...meal.absent_names, name] : meal.absent_names.filter((n) => n !== name))} />{name === 'I' ? 'Me (signed-in diner)' : name}</label>)}</fieldset>
      <div className="form-grid"><label>Party budget (INR)<input type="number" min="0" step="0.01" value={meal.budget ?? ''} onChange={(e) => change('meals', i, 'budget', e.target.value || null)} /></label></div>
      <label>Dietary instruction<input maxLength={500} value={meal.dietary_rule ?? ''} onChange={(e) => change('meals', i, 'dietary_rule', e.target.value)} /></label><DietaryChecks value={meal.dietary_tags || []} onChange={(value) => change('meals', i, 'dietary_tags', value)} />
      <label>Skip this meal<select value={meal.skipped === null ? '' : String(meal.skipped)} onChange={(e) => change('meals', i, 'skipped', e.target.value === '' ? null : e.target.value === 'true')}><option value="">Keep existing state</option><option value="false">Serve meal</option><option value="true">Skip meal</option></select></label><button type="button" onClick={() => remove('meals', i)}>Remove this calendar change</button>
    </div>)}
    {(menusOnly ? [] : intent.menu_requests).map((request, i) => <div className="draft-card" key={i}><h4>Menu constraints · {request.date_text} {request.slot}</h4><label>Available sequential cooking minutes<input type="number" min="1" max="1440" step="1" value={request.available_minutes ?? ''} onChange={(e) => change('menu_requests', i, 'available_minutes', e.target.value === '' ? null : Number(e.target.value))} /></label><DietaryChecks value={request.dietary_tags} onChange={(value) => change('menu_requests', i, 'dietary_tags', value)} /></div>)}
    {intent.menus.map((menu, i) => <div className="draft-card" key={i}><h4>Suggested dishes · {menu.date_text} {menu.slot}</h4><p className="hint">Choose dishes in the order they should cook. The backend checks recipes and dietary rules again.</p>{draft.recipes.map((recipe) => <label className="checkbox" key={recipe.slug}><input type="checkbox" checked={menu.recipe_names.includes(recipe.slug) || menu.recipe_names.includes(recipe.name)} onChange={(e) => change('menus', i, 'recipe_names', e.target.checked ? [...menu.recipe_names, recipe.slug] : menu.recipe_names.filter((name) => ![recipe.name, recipe.slug].includes(name)))} />{recipe.name}</label>)}<ol>{menu.recipe_names.map((name, position) => <li key={name}>{name} <button type="button" disabled={position === 0} onClick={() => { const names = [...menu.recipe_names]; [names[position - 1], names[position]] = [names[position], names[position - 1]]; change('menus', i, 'recipe_names', names); }}>Earlier</button></li>)}</ol></div>)}
    {(menusOnly ? [] : intent.pantry).map((row, i) => <div className="draft-card" key={i}><h4>Pantry observation</h4><label>Ingredient<input required value={row.ingredient} onChange={(e) => change('pantry', i, 'ingredient', e.target.value)} /></label><label>Observation type<select value={row.kind} onChange={(e) => change('pantry', i, 'kind', e.target.value)}><option value="measured">Measured balance</option><option value="empty">Checked and empty</option><option value="coverage">Enough for one meal only</option><option value="receipt">Existing delivery received</option></select></label>{['measured', 'receipt'].includes(row.kind) && <div className="form-grid"><label>Quantity<input type="number" min="0" step="any" value={row.quantity ?? ''} onChange={(e) => change('pantry', i, 'quantity', e.target.value || null)} /></label><label>Unit<input value={row.unit || ''} onChange={(e) => change('pantry', i, 'unit', e.target.value || null)} /></label></div>}{row.kind === 'coverage' && <label>Meal date words or YYYY-MM-DD<input value={row.date_text || ''} onChange={(e) => change('pantry', i, 'date_text', e.target.value || null)} /></label>}{row.kind === 'receipt' && <label>Existing order number<input value={row.order_reference || ''} onChange={(e) => change('pantry', i, 'order_reference', e.target.value || null)} /></label>}<button type="button" onClick={() => remove('pantry', i)}>Remove this observation</button></div>)}
    <div className="button-row"><button className="primary">Update review</button><button type="button" onClick={onCancel}>Cancel edits</button></div>
  </fieldset></form>;
}

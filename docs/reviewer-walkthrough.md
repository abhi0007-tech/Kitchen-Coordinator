# Reviewer walkthrough — 80 seconds

A timed shot list and narration for presenting the household and cook workflow.
This document is a recording script; no video is included.

Run the app locally at `http://127.0.0.1:5173`, or use the deployment of this branch.
Start a fresh **Try demo** session using the lower-right button. Today opens
first with editable sample menus. **Weekly plan** is one click away, with
labelled, unsaved examples for empty meals. Select **Show walkthrough**
for the **Plan → Menu → Groceries → Revise** guide. It switches demo roles and
opens the correct screen; **Next step** only advances the guide, not the saved
kitchen plan.
Keep the Friday/Saturday dates visible.
For a mobile presentation, use a 390 px browser viewport and check the layout
before recording. Capture only the app and use the same session for both roles.

| Time | Screen/action | Narration |
| --- | --- | --- |
| 0–8 s | Landing page → **Try demo → Show walkthrough**; show the four-step guide and scenario dates | “Kitchen Coordinator gives this reviewer a private four-person household and an assigned cook. Both roles share the same saved kitchen.” |
| 8–22 s | **Open household request** → **Use Saturday example** → **Review request**. Show existing 4 and proposed 12; scroll to confirm | “Eight guests join the four family members at seven on Saturday, vegetarian, with a three-thousand-rupee budget. This labelled offline demo runs through LangGraph. The preview resolves twelve diners; the saved calendar is still unchanged.” |
| 22–30 s | **Confirm displayed changes**; show Saturday's 12 portions and time | “Only confirmation saves the plan. FastAPI checks household permissions and calculates the portions.” |
| 30–43 s | **Show walkthrough → Menu → Open cook’s menu** → add dal tadka first, jeera rice second → **Save menu** | “The cook chooses both dishes. For twelve, the backend calculates six hundred grams of dal and nine hundred grams of rice, starting at five fifty-five and six thirty-five.” |
| 43–56 s | **Show walkthrough → Groceries → Open shared grocery list**. Show rice total; expand **Which dishes need it, and when?** | “Friday already needs one hundred and fifty grams of rice. Five hundred grams in the pantry and a three-hundred-gram on-time delivery leave two hundred and fifty grams to buy. The same supply is allocated only once.” |
| 56–68 s | **Show walkthrough → Revise → Edit Saturday guests** → guests 8 → 6 → **Save meal** | “Two guests cancel. Changing the guest field replaces its value. Both dishes stay saved and the dinner becomes ten portions.” |
| 68–80 s | **Show walkthrough → View revised grocery list**; show 100 g rice; refresh and show the saved summary | “The recipe now needs seven hundred and fifty grams of rice. The shared shopping quantity drops to one hundred grams and survives refresh. Purchases happen elsewhere; this app records approvals and deliveries.” |

If the interface needs more scrolling, edit pauses to keep the recording within
60–90 seconds without cutting out preview, confirmation, or the two grocery
quantities. Show the offline-response label clearly; this is not a live LLM demo.

## Supplementary checks outside the recording

- **Household → Today → Breakfast** opens the dish picker. Search for poha and
  send the request. **Cook → header notification bell → Review breakfast request
  → Use requested dishes → Save menu** demonstrates the request-to-menu flow.
  Read status survives refresh; new choices notify the cook again. Keep this
  separate from the timed party example if changing menus affects shared stock.

- **Household → Meal calendar → Plan with a message → New request** (if a draft
  is open) → **Try a clarification → Review request** asks total diners or
  additional guests. Answer **eight total**; proposed portions become 8. Discard
  the draft to preserve the saved meal.
- In a separate fresh demo, confirm the Saturday example and cook's menu. On
  the **Party budget & owner approval** section, **Save budget & estimates**,
  **Submit saved plan for review**.
  Switch to Household, enter explicit approved amount 3000 if prices are missing,
  and **Approve displayed version**. Missing prices stay labelled missing.
- Switch to Cook → **More kitchen tools → Purchases & deliveries**. Receive **200 g** of the seeded
  300 g rice order, remainder **Still expected**. Stock becomes **700 g** and
  outstanding incoming becomes **100 g**. Repeating the same request key is a
  retry, not a second delivery; this is covered by the automated HTTP tests.
  A new receipt form submission with a new key represents another real delivery.
- **Meal calendar → Friday dinner → Review usage & complete meal → Confirm completion & deduct
  stock** subtracts 150 g once; stock becomes **550 g** after that receipt.
  Duplicate completion is safe and the completed meal has no cooking tasks.
- Use a genuinely independent profile/cookie jar (normal versus private, or
  different browser profiles). Two tabs in one profile share one demo; private
  windows may also share one private session. Foreign household reads and writes
  must fail, not reveal the first session's plan.
- Provider failure, stale previews, discarded drafts, duplicate confirmations,
  receipts and completions are covered by the backend tests. For a live-provider
  presentation, configure it server-side using the configuration guide.

## Optional weekly-menu tour

Use a separate fresh demo session: **Cook → Weekly plan → Suggest sample week**.
Show breakfast, lunch, and dinner across seven days, replace a dish with **Edit
suggestion → Update review**, and select **Confirm weekly menu**. Switch to
Household to show the saved dishes. Examples and drafts stay visibly distinct
from confirmed menus. This path uses the offline demo model. Confirming extra
meals changes the grocery demand, so keep it separate from the timed 250 g →
100 g rice scenario. See [weekly meal planning](weekly-meal-plan.md).

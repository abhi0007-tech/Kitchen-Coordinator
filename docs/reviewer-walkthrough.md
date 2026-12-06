# Reviewer walkthrough — 80 seconds

**Recording pending.** No video was recorded. The browser access host was
unavailable. Access to the existing Chrome window was rejected by automatic
approval review because it contained unrelated private content. Neither a
physical phone nor browser emulation was used. The following is a timed shot
list and narration, not a claim of recorded or hosted browser verification.

Use the verified local app at `http://127.0.0.1:5173`, or replace it with the
verified HTTPS URL once Rancher deployment is complete. Record a fresh **Try
demo** session, not the shared local password accounts. Keep the displayed Friday
and Saturday dates in view. Use a 390 px browser viewport after checking the
layout. Capture only this app and use the same browser session for both roles.

| Time | Screen/action | Narration |
| --- | --- | --- |
| 0–8 s | Landing page → **Try demo**; show private kitchen/date banner | “Kitchen Coordinator gives this reviewer a private four-person household and an assigned cook. Both roles share the same saved kitchen.” |
| 8–22 s | **Saturday dinner** → **Use Saturday example** → **Preview request**. Show existing 4 and proposed 12; scroll to confirm | “Eight guests join the four family members at seven on Saturday, vegetarian, with a three-thousand-rupee budget. This labelled offline demo runs through LangGraph. The preview resolves twelve diners; the saved calendar is still unchanged.” |
| 22–30 s | **Confirm displayed changes**; show Saturday's 12 portions and time | “Only confirmation saves the plan. FastAPI checks household permissions and calculates the portions.” |
| 30–43 s | **Cook** → **Saturday dinner** → select dal tadka first, jeera rice second → **Save menu** | “The cook chooses both dishes. For twelve, the backend calculates six hundred grams of dal and nine hundred grams of rice, starting at five fifty-five and six thirty-five.” |
| 43–56 s | **Check ingredients** → **Open grocery list**, keeping Friday–Saturday window. Show rice allocations/total | “Friday already needs one hundred and fifty grams of rice. Five hundred grams in the pantry and a three-hundred-gram on-time delivery leave two hundred and fifty grams to buy. The same supply is allocated only once.” |
| 56–68 s | **Household** → **Saturday dinner** → guests 8 → 6 → **Save meal** | “Two guests cancel. Changing the guest field replaces its value. Both dishes stay saved and the dinner becomes ten portions.” |
| 68–80 s | **Cook** → **Friday & Saturday groceries**; show 100 g rice; refresh and show same result | “The recipe now needs seven hundred and fifty grams of rice. The shared shopping quantity drops to one hundred grams and survives refresh. Purchases happen elsewhere; this app records approvals and deliveries.” |

If the interface needs more scrolling, edit pauses to keep the recording within
60–90 seconds without cutting out preview, confirmation, or the two grocery
quantities. Show the offline-response label clearly; this is not a live LLM demo.

## Supplementary checks outside the recording

- **Household → Try a clarification → Preview request** asks total diners or
  additional guests. Answer **eight total**; proposed portions become 8. Discard
  the draft to preserve the saved meal.
- In a separate fresh demo, confirm the Saturday example and cook's menu. On
  the party panel, **Save budget & estimates**, **Submit saved plan for review**.
  Switch to Household, enter explicit approved amount 3000 if prices are missing,
  and **Approve displayed version**. Missing prices stay labelled missing.
- Switch to Cook → **Purchases & deliveries**. Receive **200 g** of the seeded
  300 g rice order, remainder **Still expected**. Stock becomes **700 g** and
  outstanding incoming becomes **100 g**. Repeating the same request key is a
  retry, not a second delivery; this is covered by the automated HTTP tests.
  A new receipt form submission with a new key represents another real delivery.
- **Friday dinner → Review usage & complete meal → Confirm completion & deduct
  stock** subtracts 150 g once; stock becomes **550 g** after that receipt.
  Duplicate completion is safe and the completed meal has no cooking tasks.
- Use a genuinely independent profile/cookie jar (normal versus private, or
  different browser profiles). Two tabs in one profile share one demo; private
  windows may also share one private session. Foreign household reads and writes
  must fail, not reveal the first session's plan.
- Provider failure, stale previews, discarded drafts, duplicate confirmations,
  receipts and completions are covered by the backend tests. Live provider and
  hosted phone-width checks remain pending as described in the README.

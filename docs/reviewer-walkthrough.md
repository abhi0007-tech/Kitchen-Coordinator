# Reviewer walkthrough — two minutes

Use a fresh **Try demo** session. Household and Cook share this session's private
household. **Open Saturday** points to the displayed scenario date on either role.
The demo uses labelled offline model responses; no paid key is needed.

| Time | On screen | Narration |
| --- | --- | --- |
| 0–15 s | Try demo; show Home's three meals and three household tabs | “Kitchen Coordinator lets a household choose meals and gives its cook one clear preparation plan.” |
| 15–30 s | Open Saturday; Use Saturday example; Review request | “One message adds eight guests to four household members, asks for vegetarian dinner at seven, and suggests dishes.” |
| 30–45 s | Review 12 diners, menu and dietary rule; Confirm displayed changes | “This is a proposal. The calendar and menu change together only when the household confirms.” |
| 45–65 s | Switch Cook; Saturday; View cooking details | “The cook sees the same dinner for twelve. FastAPI scales dal to six hundred grams and rice to nine hundred.” |
| 65–80 s | Groceries; show 250 g rice to buy | “Friday's demand, recorded stock and an on-time incoming order share one allocation. The list needs two hundred and fifty grams.” |
| 80–100 s | Household; Open Saturday; dinner's People & dietary needs; guests 8 → 6; save | “When plans change, the dishes stay. Ten people now need seven hundred and fifty grams of rice.” |
| 100–115 s | Cook; Groceries; show 100 g rice to buy | “Both roles use the same saved plan. Shopping drops to one hundred grams without double-counting any supply.” |
| 115–120 s | Cooking plan; Open Saturday; Mark as prepared | “The cook marks the meal prepared. Retrying is safe, and both sides see the saved status.” |

## Recording

The silent browser recording is generated at
`.local/mvp-review/kitchen-coordinator-walkthrough.webm`. The narration table
above is its voiceover script. The video uses synthetic demo accounts and the
offline model. Generated recordings remain outside Git.

To record again, use a disposable PostgreSQL database with the documented test
setup. From `backend/`, after building the frontend and installing Playwright:

```powershell
$env:KC_RECORD_DEMO='true'
..\.venv\Scripts\python.exe -m pytest -q tests/browser/test_guided_demo.py::test_guided_demo_confirms_scales_revises_and_preserves_isolation
Remove-Item Env:KC_RECORD_DEMO
```

The normal suite has no recording delays. Set `KC_BROWSER_CHANNEL=msedge` when
using installed Edge instead of Playwright Chromium.

## Additional checks

- Try a clarification → “eight total” → review eight diners → discard. The saved plan stays unchanged.
- With the model unavailable, use Choose breakfast and confirm a catalog dish manually.
- Refresh both roles; repeat a confirmation or preparation action. No duplicate menu or stock deduction occurs.
- Start a second independent browser session. Its records are separate and the first household's IDs return 404.
- The main navigation has no Pantry or purchase/approval tools. Those advanced APIs and their regression tests remain.

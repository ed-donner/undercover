# UnderCover Insights · Would you raise the $1,000 limit?

*Stefan · Week 1, Day 3*

I started by changing `BRAND.md` to give my pilot its own look. Then I imagined showing the dashboard to the head of claims and getting two questions.

**“Customers claimed $30,550. We’ve paid $4,936. Where did the rest go?”**

**“If I raise the sign-off limit to $2,500, how much money will go through without a second pair of eyes?”**

I added an [Insights tab to my pilot](https://github.com/Sewald001/undercover/tree/week1day3-stefan_e) so you can answer both questions yourself.

## Follow the money

My first idea was to subtract payments from claims. That left a tempting number on the screen. But calling the $25,614 difference “savings” would have been quite a story to tell the customer still waiting for a payout.

The **waterfall chart** lets you follow the money from the original requests to recorded payments. Click any bar to see which claims contributed and by how much. In one run, **$7,140 had already been approved** and was waiting for a handler to sign off.

## Take the manager’s seat

Before moving the slider, guess how much extra money would qualify for automatic payment if you raised the limit to $2,500. Here’s what happened across the 16 approvals in my run.

| Across all approvals | $1,000 limit | $2,500 limit |
|---|---:|---:|
| Mandatory reviews | 3 | 1 |
| Value requiring sign-off | $7,140 | $3,750 |
| Eligible for automatic payment | $4,936 | $8,326 |

Two fewer reviews. **Another $3,390 eligible for automatic payment.** Would you take that trade?

The simulator applies both rules to the same approvals, including claims already paid. Move the slider as often as you like. It makes no model calls and changes no payments. The backend still enforces the real $1,000 rule.

## Try it alongside your own pilot

With the Week 1 tools installed, stop any other pilot using ports 8000 and 5173. From a folder outside your course repo, clone my branch into a separate directory.

```sh
git clone --branch week1day3-stefan_e --single-branch https://github.com/Sewald001/undercover.git undercover-insights
cd undercover-insights
uv sync
npm install
npm run dev
```

Open [Insights](http://localhost:5173/#/insights). A fresh copy starts with 25 waiting claims. Pick either route to see decisions.

- **Run the queue.** Set `OPENROUTER_API_KEY` in the new folder’s `.env` as in the course setup. In a second terminal in `undercover-insights`, run `uv run -m agent`. Model charges may apply. Your figures may differ from mine.
- **Try one claim without a key.** In the [local API docs](http://127.0.0.1:8000/docs), use **Try it out** and **Execute** for each of the two POST operations below. Use `CLM-1003` as the claim ID both times.

  1. Run `/api/claims/{claim_id}/start`.
  2. Run `/api/claims/{claim_id}/decision` with this sample body.

     ```json
     {
       "decision": "approve",
       "payout": 1500,
       "reason": "Sample approval for the sign-off demo.",
       "policy_section": "Demo"
     }
     ```

Back in Insights, select **Awaiting sign-off**. Set the proposed threshold to **$1,500**. Now try **$1,499.99**. Watch the review count change, then open the claim and check whether it was paid.

My biggest takeaway from building this with a coding agent was learning to turn a business question into a test. One cent is enough to check what “over” means. Reopening the claim checks that experimenting with a rule leaves the real payment on hold.

If you try it, I’d love to hear **what threshold you’d choose and what else you’d want to know before recommending it.**

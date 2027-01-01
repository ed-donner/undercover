# SabiClaims: UnderCover with WhatsApp claims, on Google Cloud

By Okafor Pascal

SabiClaims is my version of the UnderCover capstone. It keeps the course's claims platform (the claim agents, the dashboard, the evaluations and the context layer), adds a way for customers to make a claim over WhatsApp, and runs on Google Cloud and Vercel instead of AWS.

- **Live demo:** https://sabiclaims.vercel.app/demo
- **Code:** https://github.com/okaforpascal400/sabiclaims

The demo link signs you in with one click as a view-only guest. You can open every page, but you can't change anything or start the agent.

## What I added

**Claims over WhatsApp.** An intake agent chats with the customer and turns the conversation into a complete claim in the queue.

- It checks who the customer is, by phone number and date of birth. Code does this check, not the model.
- It reads photos of receipts and notices, and listens to voice notes.
- Every message, photo and voice note is screened for hidden instructions before the agent sees it.
- Nothing is submitted until the customer sees a summary and presses Submit claim.

It is built for WhatsApp's Cloud API. The project also has a phone simulator, which is what I have used so far, so no WhatsApp account is needed to try it locally.

**Two checks before money moves.** Both are plain code, and both send a wrong approval to a handler instead of paying it.

- The decision check catches an approval whose own reason says the claim should not be paid.
- The waiting-period check compares the length of a trip delay with the waiting period in the customer's plan.

**A deployment that costs almost nothing when idle.** The backend and the agent run on Google Cloud Run and the dashboard is on Vercel. One script turns the agent on for a demo and another turns it off. A scheduled job also turns it off every night in case I forget. Idle, it costs under $1 a month.

## Results

- **Intake evaluation:** 48 of 49 marks on my laptop and 47 of 49 in production, over six scripted customers. They include a receipt with a hidden instruction and a caller who gets the date of birth wrong three times.
- **Wrong payouts stopped:** in live runs with real models, the checks stopped two payouts the agent had wrongly approved. In one, a delay of 11 h 35 min was approved on a plan with a 12-hour waiting period.
- **Tests:** more than 1,100 automated tests.

## AWS vs Google Cloud

| Part | Ed's build on AWS | Mine |
|---|---|---|
| Backend | Lambda | Cloud Run |
| Dashboard | Lambda, with the backend | Vercel |
| Claim agent | AgentCore Runtime | Cloud Run, switched on when needed |
| Context layer | Lambda, behind the Gateway | A second container beside the agent on Cloud Run |
| Agent's keys | AgentCore Identity | Secret Manager |
| Database and sign-in | Supabase | Supabase |
| Gateway with a payment policy | AgentCore Gateway | Not yet. The agent calls the backend directly, and the backend enforces the approval limit |
| Memory per customer | AgentCore Memory | Not yet. The agent only has the claim history in the database |
| Copilot | AgentCore Runtime | Built, but not deployed yet |

## Thanks

Thank you, Ed, for the course and for UnderCover. Everything here is built on top of your work.

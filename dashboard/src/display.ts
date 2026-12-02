import type { EventType, Outcome, Status } from "./api";

export const statusLabels = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
} satisfies Record<Status, string>;

export const outcomeLabels = {
  approve: "Approved",
  decline: "Declined",
  refer: "Referred",
} satisfies Record<Outcome, string>;

export const eventLabels = {
  started: "Started working the claim",
  claim_read: "Read claim, policy and customer history",
  policy_wording_read: "Read the policy wording",
  decided: "Recorded the decision",
  failed: "Run failed and returned to the queue",
  signed_off: "Handler signed off",
  paid: "Recorded simulated payment",
} satisfies Record<EventType, string>;

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});
const date = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeZone: "UTC",
});
const timestamp = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

export const money = (cents: number) => dollars.format(cents / 100);
export const displayDate = (value: string) => date.format(new Date(value));
export const displayTime = (value: string) =>
  `${timestamp.format(new Date(value))} UTC`;

export function readable(value: string) {
  return value
    .replaceAll("_", " ")
    .replace(/^./, (letter) => letter.toUpperCase());
}

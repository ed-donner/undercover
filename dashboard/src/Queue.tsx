import { useEffect, useState } from "react";
import { type ClaimSummary, type Run, getLatestRun, listClaims } from "./api";
import { label, money } from "./format";
import { RunPanel } from "./RunPanel";
import { StatePill } from "./StatePill";

const REFRESH_MS = 3000;

function outcome(claim: ClaimSummary): string {
  if (!claim.decision) return "";
  const { decision, payout } = claim.decision;
  return decision === "approve" ? `Approve ${money(payout)}` : label(decision);
}

export function Queue() {
  const [claims, setClaims] = useState<ClaimSummary[] | null>(null);
  const [run, setRun] = useState<Run | null>(null);

  useEffect(() => {
    const load = () => {
      void listClaims().then(setClaims);
      void getLatestRun().then(setRun);
    };
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => {
      clearInterval(timer);
    };
  }, []);

  if (!claims) return <p>Loading the queue</p>;

  return (
    <>
      <RunPanel run={run} />
      <section className="panel">
        <h1>Claims queue</h1>
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th className="num">Claimed</th>
              <th>State</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td className="mono">
                  <a href={`#/claims/${claim.claim_id}`}>{claim.claim_id}</a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{label(claim.claim_type)}</td>
                <td className="num mono">{money(claim.amount_claimed)}</td>
                <td>
                  <StatePill state={claim.state} />
                </td>
                <td className="mono">{outcome(claim)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

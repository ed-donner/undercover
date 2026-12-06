import { type Claim, useApi } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { date, money, words } from "./format";
import { PolicyPanel } from "./PolicyPanel";
import { StatusPill } from "./StatusPill";
import { Steps } from "./Steps";

function ClaimDetails({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <>
      <section className="panel">
        <h2>The customer's story</h2>
        <p className="story">{claim.story}</p>
      </section>
      <section className="panel">
        <h2>Items claimed</h2>
        <table>
          <tbody>
            {claim.items.map((item) => (
              <tr key={item.description}>
                <td>{item.description}</td>
                <td className="muted">{words(item.category)}</td>
                <td className="num">{money(item.amount)}</td>
              </tr>
            ))}
            <tr className="total">
              <td>Total claimed</td>
              <td />
              <td className="num">{money(claim.amount_claimed)}</td>
            </tr>
          </tbody>
        </table>
      </section>
      <section className="panel">
        <h2>Documents</h2>
        {claim.documents.map((document) => (
          <article key={document.name} className="document">
            <h3>
              {document.name}{" "}
              <span className="muted">{words(document.type)}</span>
            </h3>
            <p>{document.content}</p>
          </article>
        ))}
      </section>
    </>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const {
    data: claim,
    error,
    reload,
  } = useApi<Claim>(`/api/claims/${claimId}`, 2000);

  if (!claim) {
    return (
      <>
        <a href="#/">Back to the queue</a>
        <h1 className="mono">{claimId}</h1>
        {error ? (
          <p role="alert">Couldn't load the claim: {error}</p>
        ) : (
          <p>Loading the claim</p>
        )}
      </>
    );
  }

  return (
    <>
      <a href="#/">Back to the queue</a>
      <div className="claim-head">
        <h1>
          <span className="mono">{claim.claim_id}</span>{" "}
          {words(claim.claim_type)}
        </h1>
        <StatusPill status={claim.status} />
      </div>
      <p className="muted">{claim.summary}</p>
      <dl className="facts">
        <div>
          <dt>Customer</dt>
          <dd>{claim.customer_name}</dd>
        </div>
        <div>
          <dt>Incident</dt>
          <dd>
            {date(claim.incident_date)}, {claim.incident_location}
          </dd>
        </div>
        <div>
          <dt>Submitted</dt>
          <dd>{date(claim.submitted_on)}</dd>
        </div>
        <div>
          <dt>Claimed</dt>
          <dd className="mono">{money(claim.amount_claimed)}</dd>
        </div>
      </dl>
      <div className="columns">
        <div>
          <DecisionPanel claim={claim} onSignedOff={reload} />
          <Steps
            claimId={claim.claim_id}
            working={claim.status === "in_progress"}
          />
        </div>
        <div>
          <ClaimDetails claim={claim} />
          <PolicyPanel
            policyId={claim.policy_id}
            customerId={claim.customer_id}
          />
        </div>
      </div>
    </>
  );
}

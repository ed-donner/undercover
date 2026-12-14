import type { ClaimStatus, ClaimSummary } from "../api";
import { formatUsd, statusLabel } from "../api";

export type QueueFilter = "all" | ClaimStatus;

const FILTERS: { value: QueueFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "waiting", label: "Waiting" },
  { value: "in_progress", label: "In progress" },
  { value: "waiting_for_sign_off", label: "Waiting for sign-off" },
  { value: "decided", label: "Decided" },
  { value: "left_for_handler", label: "Left for handler" },
];

interface QueuePanelProps {
  claims: ClaimSummary[];
  filter: QueueFilter;
  selectedId: string | null;
  onFilterChange: (filter: QueueFilter) => void;
  onSelect: (claimId: string) => void;
}

export function QueuePanel({
  claims,
  filter,
  selectedId,
  onFilterChange,
  onSelect,
}: Readonly<QueuePanelProps>) {
  const visible =
    filter === "all"
      ? claims
      : claims.filter((claim) => claim.status === filter);

  return (
    <section className="panel" aria-label="Claims queue">
      <h2 className="panel-heading">Claims queue ({visible.length})</h2>
      <div className="filter-row" role="group" aria-label="Filter by status">
        {FILTERS.map((item) => (
          <button
            key={item.value}
            type="button"
            className="filter-btn"
            aria-pressed={filter === item.value}
            onClick={() => {
              onFilterChange(item.value);
            }}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div className="queue-list">
        {visible.length === 0 ? (
          <p className="muted">No claims match this status.</p>
        ) : (
          visible.map((claim) => (
            <button
              key={claim.claim_id}
              type="button"
              className="queue-item"
              aria-current={selectedId === claim.claim_id ? "true" : undefined}
              onClick={() => {
                onSelect(claim.claim_id);
              }}
            >
              <div className="queue-item-top">
                <span className="mono">{claim.claim_id}</span>
                <span className={`badge badge-${claim.status}`}>
                  {statusLabel(claim.status)}
                </span>
              </div>
              <p className="queue-summary">{claim.summary}</p>
              <div className="queue-meta">
                <span>{claim.claim_type.replace("_", " ")}</span>
                <span className="mono">
                  {claim.payout === null
                    ? formatUsd(claim.amount_claimed)
                    : `Payout ${formatUsd(claim.payout)}`}
                </span>
              </div>
            </button>
          ))
        )}
      </div>
    </section>
  );
}

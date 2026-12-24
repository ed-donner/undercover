import type { Json } from "./types";
import { money } from "./types";

function label(key: string) {
  return key
    .replaceAll("_", " ")
    .replace(/^./, (letter) => letter.toUpperCase());
}

function Value({ value, field }: Readonly<{ value: Json; field: string }>) {
  if (value === null) return <>Not recorded</>;
  if (Array.isArray(value)) {
    if (!value.length) return <>None</>;
    return (
      <ul className="record-list">
        {value.map((item, index) => (
          <li key={`${field}-${String(index)}`}>
            <Value value={item} field={field} />
          </li>
        ))}
      </ul>
    );
  }
  if (typeof value === "object") return <RecordView record={value} />;
  if (typeof value === "boolean") return <>{value ? "Yes" : "No"}</>;
  const isMoney =
    /^(amount|amount_paid|amount_claimed|trip_cost|deductible)$|_max$|per_item_limit$/.test(
      field,
    );
  if (isMoney) return <span className="number">{money(String(value))}</span>;
  return <>{String(value)}</>;
}

export function RecordView({
  record,
}: Readonly<{ record: Record<string, Json> }>) {
  return (
    <dl className="record">
      {Object.entries(record).map(([field, value]) => (
        <div key={field}>
          <dt>{label(field)}</dt>
          <dd>
            <Value value={value} field={field} />
          </dd>
        </div>
      ))}
    </dl>
  );
}

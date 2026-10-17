import type { components } from "@/lib/api/schema";

type DiffEntry = components["schemas"]["DiffEntry"];

function fieldLabel(field: string): string {
  if (field === "title") return "Title";
  if (field === "effective_date") return "Effective date";
  if (field === "intention") return "Intention";
  if (/^assumptions\[.+\]\.state$/.test(field)) return "Assumption state";
  if (/^assumptions\[.+\]\.claim$/.test(field)) return "Assumption";
  if (/^commitments\[.+\]\.action$/.test(field)) return "Commitment";
  if (/^commitments\[.+\]\.due_at$/.test(field)) return "Commitment due date";
  if (/^commitments\[.+\]$/.test(field)) return "New commitment";
  return field;
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") return value;
  if (typeof value === "object" && "action" in value) {
    return String((value as { action: unknown }).action);
  }
  return JSON.stringify(value);
}

export function RevisionDiff({ diff }: { diff: DiffEntry[] }) {
  if (diff.length === 0) return null;
  return (
    <ul className="flex flex-col gap-1.5 text-sm">
      {diff.map((entry, index) => (
        <li key={`${entry.field}-${index}`} className="text-slate-700">
          <span className="font-medium">{fieldLabel(entry.field)}:</span>{" "}
          {entry.old === null || entry.old === undefined ? (
            <span className="text-teal-700">{formatValue(entry.new)}</span>
          ) : (
            <>
              <span className="text-slate-400 line-through">{formatValue(entry.old)}</span>{" "}
              <span aria-hidden>→</span>{" "}
              <span className="text-teal-700">{formatValue(entry.new)}</span>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}

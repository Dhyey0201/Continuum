import type { ReactNode } from "react";

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-slate-300 bg-white px-6 py-10">
      <p className="text-sm font-medium text-slate-900">{title}</p>
      <p className="max-w-xl text-sm text-slate-600">{body}</p>
      {action}
    </div>
  );
}

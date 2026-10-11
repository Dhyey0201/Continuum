import { PageHeader } from "@/components/ui/page-header";

const CONTROLS = [
  {
    title: "Capture permission",
    body: "Allow Continuum to draft decisions from text you submit. Nothing is saved until you confirm it.",
  },
  {
    title: "Cloud processing",
    body: "Decision drafting uses Amazon Bedrock to extract structured proposals. Disabling this falls back to a clearly labeled deterministic demo mode.",
  },
  {
    title: "Source permissions",
    body: "Which connected sources (e.g. a mock calendar) are allowed to submit events that Continuum can compare against your assumptions.",
  },
];

export default function TrustCenterPage() {
  return (
    <div>
      <PageHeader
        title="Trust Center"
        description="Continuum is private by default. Review and control what it's allowed to do."
      />

      <div className="flex flex-col gap-4">
        {CONTROLS.map((control) => (
          <div
            key={control.title}
            className="flex items-start justify-between gap-6 rounded-lg border border-slate-200 bg-white p-5"
          >
            <div>
              <p className="text-sm font-medium text-slate-900">{control.title}</p>
              <p className="mt-1 max-w-xl text-sm text-slate-600">{control.body}</p>
            </div>
            <span className="shrink-0 rounded-sm bg-slate-100 px-2 py-1 text-xs font-medium text-slate-500">
              Coming soon
            </span>
          </div>
        ))}

        <div className="flex items-start justify-between gap-6 rounded-lg border border-red-200 bg-red-50 p-5">
          <div>
            <p className="text-sm font-medium text-red-900">Delete all data</p>
            <p className="mt-1 max-w-xl text-sm text-red-700">
              Permanently remove your decisions, assumptions, commitments and
              evidence. This cannot be undone.
            </p>
          </div>
          <button
            type="button"
            disabled
            aria-disabled="true"
            className="shrink-0 rounded-md border border-red-300 px-3 py-2 text-sm font-medium text-red-700 opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-600"
          >
            Delete
          </button>
        </div>
      </div>
    </div>
  );
}

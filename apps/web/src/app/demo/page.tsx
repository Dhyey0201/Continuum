import { PageHeader } from "@/components/ui/page-header";

const SCENARIOS = [
  { name: "Friday became Saturday", description: "The scripted contradiction + revision walkthrough." },
  { name: "Unrelated event", description: "A calendar change that should not raise an alert." },
];

export default function DemoControlsPage() {
  return (
    <div>
      <PageHeader
        title="Demo controls"
        description="Scripted scenario switches and synthetic time/event injection for rehearsals. Hidden outside development builds."
      />

      <div className="flex flex-col gap-3">
        {SCENARIOS.map((scenario) => (
          <div
            key={scenario.name}
            className="flex items-center justify-between gap-6 rounded-lg border border-slate-200 bg-white p-5"
          >
            <div>
              <p className="text-sm font-medium text-slate-900">{scenario.name}</p>
              <p className="mt-1 text-sm text-slate-600">{scenario.description}</p>
            </div>
            <button
              type="button"
              disabled
              aria-disabled="true"
              className="shrink-0 rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
            >
              Load scenario
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

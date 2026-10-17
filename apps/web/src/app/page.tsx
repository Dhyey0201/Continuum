import { CaptureFlow } from "@/components/conversation/capture-flow";
import { McpTracePanel } from "@/components/mcp/mcp-trace-panel";
import { EmptyState } from "@/components/ui/empty-state";

const SAMPLE_SCENARIOS = [
  "I'm visiting my parents Saturday, since my presentation is Friday. Remind me to book a train Friday evening.",
  "I'll finish my essay draft by Wednesday night because my writing center appointment is Thursday at 2pm.",
];

export default function Home() {
  return (
    <div className="flex flex-col gap-10">
      <section>
        <p className="text-sm font-medium text-teal-700">
          Continuum only saves decisions you confirm.
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">
          Tell Continuum about a decision.
        </h1>
        <p className="mt-3 max-w-2xl text-sm text-slate-600">
          Describe what you decided and why. Continuum will draft the decision,
          its assumptions and any commitments for you to review before saving
          anything.
        </p>
      </section>

      <CaptureFlow sampleScenarios={SAMPLE_SCENARIOS} />

      <McpTracePanel />

      <section aria-labelledby="reviews-heading">
        <h2 id="reviews-heading" className="text-sm font-semibold text-slate-900">
          Active reviews
        </h2>
        <div className="mt-4">
          <EmptyState
            title="No active reviews right now."
            body="When new information contradicts an assumption behind one of your decisions, it will show up here for you to review."
          />
        </div>
      </section>
    </div>
  );
}

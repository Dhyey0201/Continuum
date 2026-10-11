import { EmptyState } from "@/components/ui/empty-state";

const SAMPLE_SCENARIOS = [
  "I'm visiting my parents Saturday, since my presentation is Friday. Remind me to book a train Friday evening.",
  "I'm submitting the grant application next Tuesday because the review board meets Wednesday.",
  "I booked the dentist for 9am because I don't have class until 11 that day.",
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

      <section aria-labelledby="capture-heading" className="rounded-lg border border-slate-200 bg-white p-6">
        <h2 id="capture-heading" className="text-sm font-semibold text-slate-900">
          Describe a decision
        </h2>
        <form className="mt-4 flex flex-col gap-3 sm:flex-row">
          <label htmlFor="decision-text" className="sr-only">
            Describe a decision
          </label>
          <input
            id="decision-text"
            name="decision-text"
            type="text"
            placeholder="e.g. I'm visiting my parents Saturday, since my presentation is Friday…"
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          />
          <button
            type="submit"
            disabled
            aria-disabled="true"
            title="Capture is wired up once the engine contract is connected"
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          >
            Draft decision
          </button>
        </form>
        <p className="mt-2 text-xs text-slate-500">
          Voice input is an optional convenience where your browser supports it.
          Typing always works.
        </p>
      </section>

      <section aria-labelledby="scenarios-heading">
        <h2 id="scenarios-heading" className="text-sm font-semibold text-slate-900">
          Try a sample scenario
        </h2>
        <ul className="mt-4 grid gap-3 sm:grid-cols-3">
          {SAMPLE_SCENARIOS.map((scenario) => (
            <li
              key={scenario}
              className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-700"
            >
              {scenario}
            </li>
          ))}
        </ul>
      </section>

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

import fs from "node:fs";
import path from "node:path";
import type { components } from "@/lib/api/schema";

type DecisionProposal = components["schemas"]["DecisionProposal"];
type DecisionGraph = components["schemas"]["DecisionGraph"];

/**
 * Backs the capture flow with the exact scenario fixtures in `packages/contracts/fixtures`
 * while `services/engine` still returns 501 for these routes (see that package's README).
 * Once the engine implements extraction/persistence, the route handlers in
 * `src/app/api/v1/**` try it first and only fall back to this when it 501s or is unreachable.
 */

const FIXTURES_DIR = path.join(process.cwd(), "..", "..", "packages", "contracts", "fixtures");
const FIXTURE_FILES = ["family-trip.json", "study-deadline.json", "negative-unrelated-event.json"];

type FixtureStep = {
  id: string;
  request: { method: string; path: string; body: unknown };
  response: { status: number; body: unknown };
};

type Fixture = { scenario: string; title: string; steps: FixtureStep[] };

let cache: Fixture[] | null = null;

function loadFixtures(): Fixture[] {
  if (cache) return cache;
  cache = FIXTURE_FILES.map((file) => {
    const raw = fs.readFileSync(path.join(FIXTURES_DIR, file), "utf-8");
    return JSON.parse(raw) as Fixture;
  });
  return cache;
}

function stepsFor(requestPath: string, method: string): { fixture: Fixture; step: FixtureStep }[] {
  const matches: { fixture: Fixture; step: FixtureStep }[] = [];
  for (const fixture of loadFixtures()) {
    for (const step of fixture.steps) {
      if (step.request.method === method && step.request.path === requestPath) {
        matches.push({ fixture, step });
      }
    }
  }
  return matches;
}

export type FixtureMatch<T> = { scenario: string; body: T };

/** Find the scripted extraction draft for this exact input text, if any scenario covers it. */
export function findExtractFixture(text: string): FixtureMatch<DecisionProposal> | null {
  const needle = text.trim();
  for (const { fixture, step } of stepsFor("/api/v1/decisions/extract", "POST")) {
    const body = step.request.body as { text: string };
    if (body.text.trim() === needle) {
      return { scenario: fixture.scenario, body: step.response.body as DecisionProposal };
    }
  }
  return null;
}

/** Find the scripted save result for a proposal that came from one of our extract fixtures. */
export function findConfirmFixture(proposalId: string): FixtureMatch<DecisionGraph> | null {
  for (const { fixture, step } of stepsFor("/api/v1/decisions", "POST")) {
    const body = step.request.body as { proposal: { proposal_id: string } };
    if (body.proposal.proposal_id === proposalId) {
      return { scenario: fixture.scenario, body: step.response.body as DecisionGraph };
    }
  }
  return null;
}

/**
 * The canned response is keyed by proposal_id, so it can't know about edits the user made
 * to the draft. Overlay the title/assumption claims/commitment actions they actually submitted
 * (matched positionally, since refs like "a1"/"c1" preserve extraction order) so the saved
 * decision shown back to them matches what they edited, not the scripted original.
 */
export function applyProposalEdits(graph: DecisionGraph, proposal: DecisionProposal): DecisionGraph {
  const assumptions = proposal.assumptions ?? [];
  const commitments = proposal.commitments ?? [];
  return {
    ...graph,
    decision: { ...graph.decision, title: proposal.decision.title },
    assumptions: graph.assumptions.map((assumption, index) =>
      assumptions[index] ? { ...assumption, claim: assumptions[index].claim } : assumption,
    ),
    commitments: graph.commitments.map((commitment, index) =>
      commitments[index] ? { ...commitment, action: commitments[index].action } : commitment,
    ),
  };
}

type EventRequest = components["schemas"]["EventRequest"];

/** The synthetic change event a scenario fixture sends after its decision is saved. */
export function findChangeFixture(scenario: string): EventRequest | null {
  const fixture = loadFixtures().find((candidate) => candidate.scenario === scenario);
  const step = fixture?.steps.find((candidate) => candidate.id === "change");
  return step ? (step.request.body as EventRequest) : null;
}

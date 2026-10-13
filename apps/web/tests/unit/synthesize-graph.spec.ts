import { expect, test } from "@playwright/test";
import { synthesizeDecisionGraph } from "@/lib/demo/synthesize-graph";
import type { components } from "@/lib/api/schema";

type DecisionProposal = components["schemas"]["DecisionProposal"];

const INPUT_TEXT = "I'm visiting my parents Saturday, since my presentation is Friday. Remind me to book a train.";

const PROPOSAL: DecisionProposal = {
  proposal_id: "b0000000-0000-4000-8000-000000000099",
  schema_version: "1.0",
  input_text: INPUT_TEXT,
  timezone: "America/Phoenix",
  decision: {
    title: "Visit parents Saturday",
    intention: "Visit my parents",
    effective_date: "2026-10-17",
    evidence_span: { start: 0, end: 32, text: "I'm visiting my parents Saturday" },
  },
  stated_reasons: [
    {
      text: "My presentation is on Friday",
      evidence_span: { start: 34, end: 65, text: "since my presentation is Friday" },
    },
  ],
  assumptions: [
    {
      ref: "a1",
      claim: "Work presentation is on Friday, October 16",
      importance: "high",
      evidence_span: { start: 40, end: 65, text: "my presentation is Friday" },
    },
  ],
  commitments: [
    {
      ref: "c1",
      action: "Book a train to visit parents",
      due_at: "2026-10-16T18:00:00-07:00",
      evidence_span: { start: 67, end: 91, text: "Remind me to book a train" },
    },
  ],
  edges: [
    {
      from_ref: "decision",
      relation: "DEPENDS_ON",
      to_ref: "a1",
      status: "stated",
      evidence_span: { start: 34, end: 65, text: "since my presentation is Friday" },
    },
    {
      from_ref: "c1",
      relation: "DEPENDS_ON",
      to_ref: "decision",
      status: "stated",
      evidence_span: { start: 67, end: 91, text: "Remind me to book a train" },
    },
  ],
  time_mentions: [],
  questions: [],
  warnings: [],
  confidence: "high",
  extraction: { mode: "deterministic_demo", model_id: null },
};

test("builds a schema-shaped graph from a proposal that has no fixture match", () => {
  const graph = synthesizeDecisionGraph(PROPOSAL);

  expect(graph.decision.title).toBe("Visit parents Saturday");
  expect(graph.decision.status).toBe("active");
  expect(graph.decision.current_version).toBe(1);

  expect(graph.assumptions).toHaveLength(1);
  expect(graph.assumptions[0].state).toBe("active");
  expect(graph.assumptions[0].decision_id).toBe(graph.decision.id);

  expect(graph.commitments).toHaveLength(1);
  expect(graph.commitments[0].status).toBe("pending");
  expect(graph.commitments[0].external_action).toBe(false);

  // Every evidence id is unique, and every assumption/commitment points at a real one.
  const evidenceIds = new Set(graph.evidence.map((item) => item.id));
  expect(evidenceIds.size).toBe(graph.evidence.length);
  for (const id of graph.assumptions[0].evidence_ids) expect(evidenceIds.has(id)).toBe(true);

  // Both edges resolved to real node ids, and stated edges cite real evidence.
  expect(graph.edges).toHaveLength(2);
  for (const edge of graph.edges) {
    expect(edge.status).toBe("stated");
    expect(edge.provenance_evidence_id).not.toBeNull();
    expect(evidenceIds.has(edge.provenance_evidence_id as string)).toBe(true);
  }
  const decisionToAssumption = graph.edges.find((edge) => edge.from_kind === "decision");
  expect(decisionToAssumption?.to_kind).toBe("assumption");
  expect(decisionToAssumption?.to_id).toBe(graph.assumptions[0].id);
  const commitmentToDecision = graph.edges.find((edge) => edge.from_kind === "commitment");
  expect(commitmentToDecision?.to_id).toBe(graph.decision.id);

  expect(graph.open_alert_ids).toEqual([]);
});

test("reflects whatever title and assumption claims are in the submitted proposal", () => {
  const edited: DecisionProposal = {
    ...PROPOSAL,
    decision: { ...PROPOSAL.decision, title: "Visit parents this weekend" },
    assumptions: [{ ...PROPOSAL.assumptions![0], claim: "Edited claim" }],
  };

  const graph = synthesizeDecisionGraph(edited);

  expect(graph.decision.title).toBe("Visit parents this weekend");
  expect(graph.assumptions[0].claim).toBe("Edited claim");
});

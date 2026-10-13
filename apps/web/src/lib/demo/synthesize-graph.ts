import type { components } from "@/lib/api/schema";

type DecisionProposal = components["schemas"]["DecisionProposal"];
type DecisionGraph = components["schemas"]["DecisionGraph"];
type Evidence = components["schemas"]["Evidence"];
type Edge = components["schemas"]["Edge"];

/**
 * `POST /api/v1/decisions` (confirm) still 501s on the engine (see services/engine's
 * decisions.py). Real extraction (`POST /decisions/extract`) is live now, though, and it mints
 * a fresh `proposal_id` on every call (see `ground_candidate` in the engine), so the three
 * hardcoded `packages/contracts/fixtures` proposal ids almost never match a real draft any more.
 *
 * This builds a schema-shaped `DecisionGraph` straight from whatever proposal the user actually
 * confirmed, so the capture flow keeps working for any input, not just the three scripted
 * scenarios. It is clearly labelled (see DEMO_SOURCE_HEADER) and not persisted anywhere; refresh
 * the page and it's gone. Once the engine implements real persistence, this whole file goes away.
 */
export function synthesizeDecisionGraph(proposal: DecisionProposal): DecisionGraph {
  const now = new Date().toISOString();
  const decisionId = crypto.randomUUID();
  const evidence: Evidence[] = [];
  const edges: Edge[] = [];

  function addEvidence(span: { start: number; end: number; text: string } | null | undefined) {
    if (!span) return null;
    const id = crypto.randomUUID();
    evidence.push({
      id,
      source_type: "user_conversation",
      source_ref: null,
      excerpt: span.text,
      captured_at: now,
      claim_span: { start: span.start, end: span.end },
      trust_tier: "user_stated",
      event_id: null,
    });
    return id;
  }

  addEvidence(proposal.decision.evidence_span);
  for (const reason of proposal.stated_reasons ?? []) addEvidence(reason.evidence_span);

  const refToId = new Map<string, string>([["decision", decisionId]]);

  const assumptions = (proposal.assumptions ?? []).map((assumption) => {
    const id = crypto.randomUUID();
    refToId.set(assumption.ref, id);
    const evidenceId = addEvidence(assumption.evidence_span);
    return {
      id,
      decision_id: decisionId,
      claim: assumption.claim,
      valid_from: assumption.valid_from ?? null,
      valid_until: assumption.valid_until ?? null,
      state: "active" as const,
      importance: assumption.importance,
      evidence_ids: evidenceId ? [evidenceId] : [],
    };
  });

  const commitments = (proposal.commitments ?? []).map((commitment) => {
    const id = crypto.randomUUID();
    refToId.set(commitment.ref, id);
    addEvidence(commitment.evidence_span);
    return {
      id,
      decision_id: decisionId,
      action: commitment.action,
      due_at: commitment.due_at ?? null,
      status: "pending" as const,
      external_action: false as const,
    };
  });

  for (const edge of proposal.edges ?? []) {
    const fromId = refToId.get(edge.from_ref);
    const toId = refToId.get(edge.to_ref);
    if (!fromId || !toId) continue; // an unresolved ref means a malformed proposal; skip it
    const provenanceEvidenceId = addEvidence(edge.evidence_span);
    if (edge.status === "stated" && !provenanceEvidenceId) continue; // stated edges need a quote
    edges.push({
      id: crypto.randomUUID(),
      from_kind: nodeKind(edge.from_ref),
      from_id: fromId,
      relation: edge.relation,
      to_kind: nodeKind(edge.to_ref),
      to_id: toId,
      status: edge.status,
      provenance_evidence_id: provenanceEvidenceId,
    });
  }

  return {
    decision: {
      id: decisionId,
      title: proposal.decision.title,
      intention: proposal.decision.intention ?? null,
      status: "active",
      effective_date: proposal.decision.effective_date ?? null,
      current_version: 1,
      created_at: now,
      updated_at: now,
    },
    assumptions,
    commitments,
    evidence,
    edges,
    open_alert_ids: [],
  };
}

/** Refs follow the fixed pattern `decision | a1-a5 | c1-c5` (enforced by the engine's schema). */
function nodeKind(ref: string): "decision" | "assumption" | "commitment" {
  if (ref === "decision") return "decision";
  return ref.startsWith("a") ? "assumption" : "commitment";
}

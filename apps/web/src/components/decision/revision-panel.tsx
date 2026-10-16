"use client";

import { useState } from "react";
import { RevisionForm } from "@/components/decision/revision-form";
import type { components } from "@/lib/api/schema";

type Decision = components["schemas"]["Decision"];
type Assumption = components["schemas"]["Assumption"];
type Commitment = components["schemas"]["Commitment"];

export function RevisionPanel({
  decision,
  assumptions,
  commitments,
}: {
  decision: Decision;
  assumptions: Assumption[];
  commitments: Commitment[];
}) {
  const [open, setOpen] = useState(false);

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="rounded-md border border-teal-300 px-4 py-2 text-sm font-medium text-teal-800 hover:bg-teal-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
      >
        Revise this decision
      </button>
    );
  }

  return (
    <RevisionForm
      decision={decision}
      assumptions={assumptions}
      commitments={commitments}
      onClose={() => setOpen(false)}
    />
  );
}

"use client";

import { useState } from "react";
import { ImpactReview } from "@/components/review/impact-review";
import { EmptyState } from "@/components/ui/empty-state";
import type { components } from "@/lib/api/schema";

type ReviewAlert = components["schemas"]["ReviewAlert"];

export function ReviewsBoard({ initialAlerts }: { initialAlerts: ReviewAlert[] }) {
  const [alerts, setAlerts] = useState(initialAlerts);
  const [justDismissed, setJustDismissed] = useState(0);

  function handleDismissed(alertId: string) {
    setAlerts((current) => current.filter((alert) => alert.id !== alertId));
    setJustDismissed((count) => count + 1);
  }

  if (alerts.length === 0) {
    return (
      <>
        <div aria-live="polite" className="sr-only">
          {justDismissed > 0 ? "Review dismissed. No open reviews remain." : ""}
        </div>
        <EmptyState
          title="No alerts."
          body="Nothing needs your attention yet. Unrelated changes to your calendar or statements won't show up here."
        />
      </>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div aria-live="polite" className="sr-only">
        {justDismissed > 0 ? "Review dismissed." : ""}
      </div>
      {alerts.map((alert) => (
        <ImpactReview key={alert.id} alert={alert} onDismissed={handleDismissed} />
      ))}
    </div>
  );
}

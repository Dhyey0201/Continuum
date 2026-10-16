import { PageHeader } from "@/components/ui/page-header";
import { ErrorState } from "@/components/ui/error-state";
import { ReviewsBoard } from "@/components/review/reviews-board";
import { callEngine, unwrapEngineOutcome } from "@/lib/api/engine-proxy";
import type { components } from "@/lib/api/schema";

type AlertList = components["schemas"]["AlertList"];

export default async function ReviewsPage() {
  const outcome = await callEngine("/api/v1/alerts?state=open", { method: "GET" });
  const { data, error } = unwrapEngineOutcome<AlertList>(outcome);

  return (
    <div>
      <PageHeader
        title="What changed?"
        description="When new information contradicts an assumption, you'll see the before and after evidence here."
      />
      {error ? (
        <ErrorState title={error.title} body={error.body} />
      ) : (
        <ReviewsBoard initialAlerts={data.items} />
      )}
    </div>
  );
}

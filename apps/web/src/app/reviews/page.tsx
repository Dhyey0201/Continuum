import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";

export default function ReviewsPage() {
  return (
    <div>
      <PageHeader
        title="What changed?"
        description="When new information contradicts an assumption, you'll see the before and after evidence here."
      />
      <EmptyState
        title="No alerts."
        body="Nothing needs your attention yet. Unrelated changes to your calendar or statements won't show up here."
      />
    </div>
  );
}

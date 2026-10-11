import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";

export default function DecisionLibraryPage() {
  return (
    <div>
      <PageHeader
        title="Decision library"
        description="Every decision you've confirmed, sorted by upcoming due date."
      />
      <EmptyState
        title="No decisions yet."
        body="Capture your first decision from Home. Confirmed decisions, and anything that needs review, will appear here."
      />
    </div>
  );
}

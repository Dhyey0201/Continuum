import { DemoControls } from "@/components/demo/demo-controls";
import { PageHeader } from "@/components/ui/page-header";

export default function DemoControlsPage() {
  return (
    <div>
      <PageHeader
        title="Demo controls"
        description="Load a scripted scenario and send its change event to the real engine, for rehearsals and the demo. The engine only allows resets in DEMO_MODE outside production."
      />
      <DemoControls />
    </div>
  );
}

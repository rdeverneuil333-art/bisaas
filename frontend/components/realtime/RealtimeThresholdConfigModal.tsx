"use client";

import { MetricThresholdPanel } from "@/components/realtime/MetricThresholdPanel";
import { Modal } from "@/components/ui/Modal";
import { REALTIME_THRESHOLD_METRIC_DEFINITIONS } from "@/lib/realtimeMetricDefinitions";
import type { MetricThresholdConfig } from "@/lib/realtimeMetricAlerts";

type Props = {
  open: boolean;
  onClose: () => void;
  config: MetricThresholdConfig;
  onChange: (config: MetricThresholdConfig) => void;
  title?: string;
};

export function RealtimeThresholdConfigModal({
  open,
  onClose,
  config,
  onChange,
  title = "Configure Thresholds",
}: Props) {
  return (
    <Modal open={open} onClose={onClose} title={title} placement="drawer" size="md">
      <MetricThresholdPanel
        definitions={REALTIME_THRESHOLD_METRIC_DEFINITIONS}
        config={config}
        onChange={onChange}
      />
    </Modal>
  );
}

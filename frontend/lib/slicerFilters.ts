import type { GlobalFilters } from "@/stores/uiStore";

/** Map slicer URL/API keys (snake_case) to global filter fields (camelCase). */
export function mergeSlicerWithGlobalFilters(
  global: GlobalFilters,
  slicerParams: Record<string, string[] | undefined>
): GlobalFilters {
  return {
    connectorIds:
      slicerParams.connector_ids?.length ? slicerParams.connector_ids : global.connectorIds,
    queueIds: slicerParams.queue_ids?.length ? slicerParams.queue_ids : global.queueIds,
    agentIds: slicerParams.agent_ids?.length ? slicerParams.agent_ids : global.agentIds,
    channels: slicerParams.channels?.length ? slicerParams.channels : global.channels,
  };
}

export const CHANNEL_OPTIONS = [
  { value: "voice", label: "Voice" },
  { value: "chat", label: "Chat" },
  { value: "email", label: "Email" },
  { value: "sms", label: "SMS" },
] as const;

export const DISPOSITION_CATEGORY_OPTIONS = [
  { value: "service", label: "Service" },
  { value: "callback", label: "Callback" },
  { value: "conversion", label: "Conversion" },
  { value: "no_contact", label: "No Contact" },
  { value: "dnc", label: "Do Not Call" },
] as const;

export const CAMPAIGN_STATUS_OPTIONS = [
  { value: "active", label: "Active" },
  { value: "paused", label: "Paused" },
  { value: "completed", label: "Completed" },
  { value: "draft", label: "Draft" },
] as const;

export const CAMPAIGN_TYPE_OPTIONS = [
  { value: "predictive", label: "Predictive" },
  { value: "progressive", label: "Progressive" },
  { value: "preview", label: "Preview" },
  { value: "manual", label: "Manual" },
] as const;

export const CSAT_MIN_OPTIONS = [
  { value: "1", label: "1+" },
  { value: "2", label: "2+" },
  { value: "3", label: "3+" },
  { value: "4", label: "4+" },
  { value: "5", label: "5" },
] as const;

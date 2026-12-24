/** The only portable request filters. Never copy the current URL or a user's private label. */
export const requestStatuses = [
  "awaiting_consent",
  "in_progress",
  "report_ready",
  "delivered",
  "expired",
  "cancelled",
] as const;

const publicChoices: Record<string, readonly string[]> = {
  status: requestStatuses,
  check_status: ["awaiting_input", "awaiting_provider"],
  sort: ["-created", "created", "due", "left", "-left"],
  overdue: ["true", "false"],
};

type Filters = Record<string, unknown>;
export function requestFilters(values: Filters, audience: "private" | "share") {
  const filters: Record<string, string> = {};
  for (const [key, options] of Object.entries(publicChoices)) {
    const value = values[key];
    if ((typeof value === "string" || typeof value === "boolean") && options.includes(String(value))) {
      filters[key] = String(value);
    }
  }
  if (audience === "private" && typeof values.q === "string" && values.q.trim()) {
    filters.q = values.q.trim().slice(0, 100);
  }
  return filters;
}

export function requestViewHref(locale: string, filters: Filters, audience: "private" | "share") {
  const params = new URLSearchParams(requestFilters(filters, audience));
  return (locale === "en" ? "/en" : "") + "/requests" + (params.size ? "?" + params.toString() : "");
}

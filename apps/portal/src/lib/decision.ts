export type Decision = "later" | "agree" | "decline";
export type Scope = { check_ids: string[]; decline_check_ids: string[] };

/** No implicit decisions, even if the browser omits a field. */
export function decisionScope(form: FormData): Scope {
  const scope: Scope = { check_ids: [], decline_check_ids: [] };
  for (const [field, decision] of form) {
    if (!field.startsWith("decision.")) continue;
    const id = field.slice("decision.".length);
    if (decision === "agree") scope.check_ids.push(id);
    if (decision === "decline") scope.decline_check_ids.push(id);
  }
  return scope;
}

export function confirmedChoice(id: string, data?: Record<string, unknown>): Decision {
  if (Array.isArray(data?.check_ids) && data.check_ids.includes(id)) return "agree";
  if (Array.isArray(data?.decline_check_ids) && data.decline_check_ids.includes(id)) return "decline";
  return "later";
}

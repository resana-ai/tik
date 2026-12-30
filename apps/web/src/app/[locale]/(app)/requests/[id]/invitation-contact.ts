type InvitationTarget = { kind: "contact"; masked: string } | { kind: "email" | "sms" | "both" | "unknown" };

/** The request's masked primary contact may differ from the invitation channel allowed by the organization. */
export function invitationContact(
  channels: readonly string[] | null | undefined,
  masked: string | null | undefined,
): InvitationTarget {
  const actual = new Set(channels);
  if (actual.size === 0 || Array.from(actual).some((c) => c !== "email" && c !== "sms")) {
    return { kind: "unknown" };
  }
  if (actual.size > 1) return { kind: "both" };
  const email = actual.has("email");
  if (masked?.includes("•••") && masked.includes("@") === email) return { kind: "contact", masked };
  return { kind: email ? "email" : "sms" };
}

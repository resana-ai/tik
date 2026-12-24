import "server-only";
import { createHmac } from "node:crypto";
import { env } from "./env";
import type { Me } from "./session";

export type Area = "requests" | "reports";
type Membership = Pick<Me, "id" | "org_id" | "can_request" | "relations" | "scopes">;

/** Bound to one tab's account, organisation and rights. The stamp grants no authority. */
export function accessStamp(me: Membership | null, area: Area): string | null {
  if (!me?.org_id) return null;
  const reader = me.can_request || me.relations.includes("hiring_manager");
  const allowed =
    area === "requests"
      ? (reader || me.relations.includes("viewer")) && me.scopes.includes("tik.requests:read")
      : reader && me.scopes.includes("tik.reports:read");
  if (!allowed) return null;
  const scope = [area, me.id, me.org_id, me.can_request, [...me.relations].sort(), [...me.scopes].sort()];
  return createHmac("sha256", env().SESSION_SECRET).update(JSON.stringify(scope)).digest("base64url");
}

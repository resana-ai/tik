import { api } from "./api/client";
import { unwrap } from "./api/server";
import type { Me } from "./session";

/** The organisation catalogue already contains the standard packages. */
export async function verificationPackages(me: Pick<Me, "org_id" | "relations" | "can_request" | "scopes"> | null) {
  const client = await api();
  const org =
    me?.org_id &&
    me.scopes.includes("tik.packages:read") &&
    (me.can_request || me.relations.some((role) => role === "hiring_manager" || role === "viewer"));
  return org
    ? (unwrap(await client.GET("/v1/org/packages")).items ?? [])
    : (unwrap(await client.GET("/v1/packages")).items ?? []);
}

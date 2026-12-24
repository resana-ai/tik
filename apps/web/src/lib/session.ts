import "server-only";
import { cookies } from "next/headers";
import { cache } from "react";
import { api } from "./api/client";
import { SESSION_COOKIE } from "./constants";

export async function hasSession(): Promise<boolean> {
  return (await cookies()).has(SESSION_COOKIE);
}

/** The signed-in user with organisations and permissions here, or null if the session is gone. */
export const getMe = cache(async function getMe() {
  const { data, response } = await (await api()).GET("/v1/me");
  if (response.status === 401) return null;
  if (!data) throw new Error(`Could not load the current user (${response.status})`);
  return data;
});

export type Me = NonNullable<Awaited<ReturnType<typeof getMe>>>;

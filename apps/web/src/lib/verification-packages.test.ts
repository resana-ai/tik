import { afterEach, expect, it, vi } from "vitest";
import { verificationPackages } from "./verification-packages";

const get = vi.hoisted(() => vi.fn());
vi.mock("./api/client", () => ({ api: async () => ({ GET: get }) }));
vi.mock("./api/server", () => ({ unwrap: (result: unknown) => result }));

const me = { org_id: "org_active", relations: ["recruiter"], can_request: true, scopes: ["tik.packages:read"] };

afterEach(() => get.mockReset());

it.each(["recruiter", "viewer", "hiring_manager"])("loads the active organisation catalogue for a %s", async (role) => {
  const items = [{ id: "standard" }, { id: "custom" }];
  get.mockResolvedValue({ items });
  const result = await verificationPackages({ ...me, can_request: role === "recruiter", relations: [role] });
  expect(get).toHaveBeenCalledWith("/v1/org/packages");
  expect(result).toEqual(items);
});

it.each([null, { ...me, org_id: null }, { ...me, scopes: [] }, { ...me, can_request: false, relations: ["member"] }])(
  "requires an organisation, role and permission before loading private packages",
  async (user) => {
    get.mockResolvedValue({ items: [{ id: "standard" }] });
    expect(await verificationPackages(user)).toEqual([{ id: "standard" }]);
    expect(get).toHaveBeenCalledExactlyOnceWith("/v1/packages");
  },
);

import "server-only";

export interface Shade {
  accent: string;
  accent_strong: string;
  accent_fg: string;
  accent_soft: string;
  on_accent: string;
}

export interface Appearance {
  apply_brand?: boolean;
  tokens?: { light?: unknown; dark?: unknown } | null;
}

type Kind = "product" | "kadr";

const COLOR = /^(#[0-9a-fA-F]{6}|rgb\(\d{1,3} \d{1,3} \d{1,3} \/ (?:0|1|0?\.\d{1,3})\))$/;
const KEYS = ["accent", "accent_strong", "accent_fg", "accent_soft", "on_accent"] as const;

function shade(value: unknown): Shade | null {
  if (!value || typeof value !== "object") return null;
  const record = value as Record<string, unknown>;
  for (const key of KEYS) {
    const color = record[key];
    if (typeof color !== "string" || !COLOR.test(color)) return null;
  }
  return record as unknown as Shade;
}

function variables(s: Shade, kind: Kind): string {
  if (kind === "kadr") return `--accent:${s.accent_fg};--accent-solid:${s.accent_strong};--focus:${s.accent_fg};`;
  return `--product:${s.accent};--product-strong:${s.accent_strong};--product-fg:${s.accent_fg};--product-soft:${s.accent_soft};--on-product:${s.on_accent};`;
}

export function themeCss(data: Appearance | null, kind: Kind): string | null {
  if (!data?.apply_brand || !data.tokens) return null;
  const light = shade(data.tokens.light);
  const dark = shade(data.tokens.dark);
  if (!light || !dark) return null;
  return `:root:root:root{${variables(light, kind)}}:root:root:root[data-theme="dark"]{${variables(dark, kind)}}`;
}

export function coreBase(): string | null {
  const raw =
    process.env.RESANA_CORE_URL ||
    process.env.OIDC_INTERNAL_URL ||
    process.env.PLATFORM_INTERNAL_URL ||
    process.env.OIDC_ISSUER ||
    "";
  return /^https?:\/\//.test(raw) ? raw.replace(/\/+$/, "") : null;
}

export async function loadAppearance(orgId: string): Promise<Appearance | null> {
  const base = coreBase();
  if (!base || !/^[A-Za-z0-9_-]{1,64}$/.test(orgId)) return null;
  try {
    const response = await fetch(`${base}/platform/v1/public/orgs/${orgId}/appearance`, {
      next: { revalidate: 300 },
      signal: AbortSignal.timeout(2000),
    });
    return response.ok ? ((await response.json()) as Appearance) : null;
  } catch {
    return null;
  }
}

export async function CompanyTheme({ orgId, kind = "product" }: { orgId?: string | null; kind?: Kind }) {
  if (!orgId) return null;
  const css = themeCss(await loadAppearance(orgId), kind);
  return css ? <style data-company-theme="">{css}</style> : null;
}

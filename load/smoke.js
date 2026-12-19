// Read-only smoke check. Use a seeded staging instance.
// BASE_URL=http://127.0.0.1:3000 API_URL=http://127.0.0.1:8000 k6 run load/smoke.js
import { check, sleep } from "k6";
import http from "k6/http";

const web = (__ENV.BASE_URL || "http://localhost:3000").replace(/\/+$/, "");
const api = (__ENV.API_URL || `${web}/api`).replace(/\/+$/, "");

export const options = {
  scenarios: {
    smoke: { executor: "per-vu-iterations", vus: 2, iterations: 3, maxDuration: "1m" },
  },
  thresholds: {
    checks: ["rate==1"],
    http_req_failed: ["rate==0"],
    "http_req_duration{kind:api}": ["p(95)<1000"],
    "http_req_duration{kind:page}": ["p(95)<2000"],
  },
};

function read(path, locale, status = 200) {
  const result = http.get(api + path, {
    headers: { "Accept-Language": locale },
    tags: { kind: "api", locale },
    redirects: 0,
    responseCallback: http.expectedStatuses(status),
  });
  if (result.status !== status) return null;
  try {
    return result.json();
  } catch {
    return null;
  }
}

export default function () {
  const locale = __VU % 2 ? "fa" : "en";
  const page = http.get(web + (locale === "fa" ? "/" : "/en"), {
    headers: { "Accept-Language": locale },
    tags: { kind: "page", locale },
  });
  check(page, {
    "localized tik landing": (res) =>
      res.status === 200 && res.body.includes(`lang="${locale}"`) && res.body.includes('data-product="tik"'),
  });
  for (const path of ["/livez", "/readyz"]) {
    check(read(path, locale), { [path]: (data) => data?.status === "ok" });
  }
  const result = read(`/v1/packages?lang=${locale}`, locale);
  check(result, {
    "verification packages": (data) =>
      Array.isArray(data?.items) &&
      data.items.length > 0 &&
      data.items.every(
        (item) => item.name_fa && item.name_en && !item.custom && item.status === "active" && item.checks.length > 0,
      ),
  });
  check(read("/v1/org/packages", locale, 401), {
    "sign-in required": (data) => data?.status === 401 && typeof data.type === "string",
  });
  sleep(1);
}

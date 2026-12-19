import path from "node:path";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");

const config: NextConfig = {
  // Keep numeric loopback origins intact so locale rewrites stay in this server.
  skipProxyUrlNormalize: true,
  output: "standalone", // small runtime image
  outputFileTracingRoot: path.join(import.meta.dirname, "../.."),
  transpilePackages: ["@resana/ui"],
  reactCompiler: true,
  // Invite forms and account actions must be in the response even when the
  // device cannot run the client script that reveals streamed boundaries.
  typedRoutes: true,
  poweredByHeader: false,
  images: { formats: ["image/avif", "image/webp"] },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Strict-Transport-Security", value: "max-age=31536000" }, // browsers read it over HTTPS only
          { key: "Referrer-Policy", value: "no-referrer" },
          // the camera only for this origin: the attendance page scans the applicant's check-in QR
          { key: "Permissions-Policy", value: "camera=(self), geolocation=(), microphone=()" },
          { key: "X-Frame-Options", value: "DENY" },
        ],
      },
    ];
  },
};

export default withNextIntl(config);

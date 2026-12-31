/* global process */
import createNextIntlPlugin from "next-intl/plugin";

// The pages hold a household's money: they load from their own host only, no other page frames them, and no other
// host learns their address. Next.js writes its start-up scripts into the page, and React its styles into elements.
const evaluated = process.env.NODE_ENV === "development" ? " 'unsafe-eval'" : ""; // `next dev` needs it
const policy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${evaluated}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const headers = [
  { key: "Content-Security-Policy", value: policy },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  // Not `no-referrer`: with it a browser sends `Origin: null` with the app's own writes, which the server refuses.
  { key: "Referrer-Policy", value: "same-origin" },
];

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone", // the image holds the server and what it imports, nothing else
  images: { unoptimized: true }, // no page optimises a picture: `sharp` is left out (no-sharp/package.json)
  poweredByHeader: false,
  headers: async () => [{ source: "/:path*", headers }],
};

// The language of a page and its words: `src/i18n/request.ts`.
export default createNextIntlPlugin()(nextConfig);

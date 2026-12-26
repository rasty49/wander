/** The browser only talks to this server, which passes API calls on to the Python backend. */
const backend = process.env.WANDER_BACKEND_URL ?? "http://127.0.0.1:8100";

/** @type {import("next").NextConfig} */
const config = {
  reactStrictMode: true,
  devIndicators: false,
  outputFileTracingRoot: import.meta.dirname,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

export default config;

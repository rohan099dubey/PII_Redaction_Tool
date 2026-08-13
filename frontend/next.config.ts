import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  // In dev, proxy /api calls to FastAPI backend
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://localhost:8000/api/:path*",
      },
    ];
  },
};

export default nextConfig;

import path from "path"
import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  // Pin the project root to this folder. Without it, Turbopack picks up any
  // stray package-lock.json higher up (e.g. in the home folder) and then
  // watches/scans that whole directory tree, which makes the dev server slow.
  turbopack: {
    root: path.join(__dirname),
  },

  async rewrites() {
    // BACKEND_URL (server-side only) is used in production: the browser keeps
    // calling /api on the web app's own address, so the session cookie stays
    // first-party, and Next.js forwards the request to the backend.
    const backendUrl =
      process.env.BACKEND_URL || process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000'

    return [
      {
        source: '/api/:path*',
        destination: `${backendUrl}/:path*`,
      },
    ]
  },
}

export default nextConfig

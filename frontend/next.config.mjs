/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Fails the production build on type errors rather than silently
  // shipping them — deliberate, matches the backend's strict-mypy stance.
  typescript: { ignoreBuildErrors: false },
  eslint: { ignoreDuringBuilds: false },
};

export default nextConfig;

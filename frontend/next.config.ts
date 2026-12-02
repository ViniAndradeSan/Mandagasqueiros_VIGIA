import type { NextConfig } from 'next';
const config: NextConfig = { poweredByHeader: false, productionBrowserSourceMaps: false, outputFileTracingRoot: process.cwd() };
export default config;

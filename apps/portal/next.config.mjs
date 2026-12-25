const basePath = (process.env.NEXT_PUBLIC_BASE_PATH || '').replace(/\/+$/, '');

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',
  trailingSlash: true,
  basePath: basePath || undefined,
  transpilePackages: ['@eco/ui', '@eco/api-client'],
  images: { unoptimized: true },
};

export default nextConfig;

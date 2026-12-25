/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',
  trailingSlash: true,
  transpilePackages: ['@eco/ui', '@eco/api-client'],
  images: { unoptimized: true },
};

export default nextConfig;

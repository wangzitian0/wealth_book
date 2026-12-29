/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone", // the image holds the server and what it imports, nothing else
  images: { unoptimized: true }, // no page optimises a picture: `sharp` is left out (no-sharp/package.json)
};

export default nextConfig;

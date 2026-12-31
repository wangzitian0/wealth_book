import type { MetadataRoute } from "next";

/** What a phone reads to put the app on its home screen and open it without the bars of a browser. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "wealth_book",
    short_name: "wealth_book",
    description: "Upload statement files, get right reports",
    id: "/",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: "#f2f3f5",
    theme_color: "#f2f3f5",
    icons: [
      { src: "/icon.svg", sizes: "any", type: "image/svg+xml" },
      { src: "/icon1.png", sizes: "192x192", type: "image/png" },
      { src: "/icon2.png", sizes: "512x512", type: "image/png" },
    ],
  };
}

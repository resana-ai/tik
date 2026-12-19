import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "تیک · Resana",
    short_name: "Tik",
    start_url: "/",
    display: "standalone",
    background_color: "#090909",
    theme_color: "#090909",
    dir: "rtl",
    lang: "fa",
    icons: [
      { src: "/icon.svg", type: "image/svg+xml", sizes: "any" },
      { src: "/icon-512.png", type: "image/png", sizes: "512x512" },
    ],
  };
}

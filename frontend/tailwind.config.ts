import type { Config } from "tailwindcss";

const color = (name: string) => `var(--${name})`;

const config: Config = {
  content: ["./src/{app,components}/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["-apple-system", "BlinkMacSystemFont", '"PingFang SC"', '"Noto Sans SC"', '"Noto Sans CJK SC"', '"Microsoft YaHei"', '"WenQuanYi Zen Hei"', "sans-serif"],
      },
      colors: {
        surface: {
          DEFAULT: color("background"),
          card: color("background-card"),
          muted: color("background-muted"),
          sunk: color("background-sunk"),
          sect: color("background-sect"),
        },
        content: {
          DEFAULT: color("foreground"),
          muted: color("foreground-muted"),
          faint: color("foreground-faint"),
          inverse: color("foreground-inverse"),
        },
        border: color("border"),
        accent: { DEFAULT: color("accent"), hover: color("accent-hover"), muted: color("accent-muted") },
        status: {
          success: color("success"),
          "success-muted": color("success-muted"),
          warning: color("warning"),
          "warning-muted": color("warning-muted"),
          error: color("error"),
          "error-muted": color("error-muted"),
        },
      },
    },
  },
};

export default config;

/** @type {import('tailwindcss').Config} */

// Màu lấy từ biến CSS trong src/index.css (:root).
// Muốn đổi tông nền cả app thì chỉ cần sửa giá trị ở :root, không phải sửa ở đây.
// Cú pháp "rgb(var(--x) / <alpha-value>)" giúp các class như bg-cyan/10 vẫn chạy được.
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: token("bg"),
        surface: token("surface"),
        surface2: token("surface2"),
        edge: token("edge"),
        ink: token("ink"),
        "ink-dim": token("ink-dim"),
        cyan: { DEFAULT: token("accent"), dim: token("accent-soft") },
        danger: token("danger"),
        warning: token("warning"),
        safe: token("safe"),
        violet: token("violet"),
      },
      fontFamily: {
        sans: ["Manrope", "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};

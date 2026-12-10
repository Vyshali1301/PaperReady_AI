/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ivory: "#F5F1EB",
        offwhite: "#FCFBF8",
        sage: "#DCEAE5",
        powder: "#DCE5F2",
        lavender: "#EADFF0",
        navy: "#293B50",
        borderwarm: "#E4DDD3",
      },
      fontFamily: {
        serif: ["Georgia", "Cambria", "Times New Roman", "Times", "serif"],
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};

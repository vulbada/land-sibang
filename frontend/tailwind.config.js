/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        malgun: ['"Malgun Gothic"', '"맑은 고딕"', 'sans-serif'],
        batang: ['"HCR Batang"', '"함초롬바탕"', 'Batang', 'serif'],
      },
    },
  },
  plugins: [],
}

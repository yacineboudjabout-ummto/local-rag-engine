import coreWebVitals from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
  { ignores: [".next/**", ".next-e2e/**", "public/pdfjs/**", "node_modules/**", "next-env.d.ts", "types/api.d.ts"] },
  ...coreWebVitals,
  ...typescript,
];

export default config;

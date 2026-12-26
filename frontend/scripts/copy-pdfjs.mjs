// PDF.js loads its worker, character maps and fonts by address at run time. They are served from
// this application, because nothing may come from the internet.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import path from "node:path";

const source = path.resolve(import.meta.dirname, "../node_modules/pdfjs-dist");
const target = path.resolve(import.meta.dirname, "../public/pdfjs");

rmSync(target, { recursive: true, force: true });
mkdirSync(target, { recursive: true });
cpSync(path.join(source, "build/pdf.worker.min.mjs"), path.join(target, "pdf.worker.min.mjs"));
for (const folder of ["cmaps", "standard_fonts", "wasm", "iccs"]) {
  cpSync(path.join(source, folder), path.join(target, folder), { recursive: true });
}
cpSync(path.join(source, "LICENSE"), path.join(target, "LICENSE"));

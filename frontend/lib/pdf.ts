import type { PDFDocumentLoadingTask, PDFDocumentProxy } from "pdfjs-dist";
import { api } from "./api";

const FILES = "/pdfjs"; // copied from pdfjs-dist by scripts/copy-pdfjs.mjs
const KEEP = 3;

/** Loaded on first use: only people who open a PDF need the 400 KB. */
export const loadPdfjs = async () => {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = `${FILES}/pdf.worker.min.mjs`;
  return pdfjs;
};

const open = new Map<string, Promise<PDFDocumentLoadingTask>>();

/** Going back and forth between sources should not read the same file again. */
export async function openPdf(documentId: string): Promise<PDFDocumentProxy> {
  let task = open.get(documentId);
  if (!task) {
    task = loadPdfjs().then((pdfjs) =>
      pdfjs.getDocument({
        url: api.originalUrl(documentId),
        cMapUrl: `${FILES}/cmaps/`,
        standardFontDataUrl: `${FILES}/standard_fonts/`,
        wasmUrl: `${FILES}/wasm/`,
        iccUrl: `${FILES}/iccs/`,
        enableXfa: false, // forms are not needed, and they can contain scripts
      }),
    );
  }
  open.delete(documentId);
  open.set(documentId, task);
  for (const [id, old] of open) {
    if (open.size <= KEEP) break;
    open.delete(id);
    void old.then((pdf) => pdf.destroy()).catch(() => undefined);
  }
  try {
    return await (
      await task
    ).promise;
  } catch (error) {
    open.delete(documentId); // a failure must not be remembered
    throw error;
  }
}

import type { Positions } from "@/types";

export interface MarkedSource {
  number: number;
  /** "Source 2: manual.pdf, page 4" */
  label: string;
  positions: Positions | null;
}

/** A chunk drawn on the page. Zones are neutral; colour would mean a strategy. */
export interface Zone {
  number: number;
  label: string;
  positions: Positions | null;
}

export interface PageProps {
  zones?: Zone[];
  activeZone?: number | null;
  onZone?: (number: number) => void;
  documentId: string;
  page: number;
  /** In pixels. 0 until it has been measured. */
  width: number;
  /** All sources of the answer that come from this document. */
  sources: MarkedSource[];
  active: number | null;
  /** The colour of the strategy that found them. */
  color: string;
  /** Number of pages, and width divided by height of the open one. */
  onReady: (pages: number, ratio: number) => void;
  onFail: (error: unknown) => void;
  onPoint: (number: number | null) => void;
  onSelect: (number: number) => void;
}

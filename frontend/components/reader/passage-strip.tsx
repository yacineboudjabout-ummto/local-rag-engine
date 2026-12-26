"use client";

import { useState } from "react";
import { useWidth } from "@/hooks/use-width";
import type { Passage } from "@/types";
import { PdfPage } from "./pdf-page";

const MARGIN = 0.1; // share of the page that is white on both sides
const HEIGHT = 190;

/** The part of the page that holds a passage, cut out of the original. */
export function PassageStrip({ passage, color }: { passage: Passage; color: string }) {
  const [box, width] = useWidth<HTMLDivElement>();
  const [ratio, setRatio] = useState(420 / 595);
  const [failed, setFailed] = useState<string | null>(null);
  const { positions } = passage;
  if (positions?.kind !== "pdf" || failed === passage.chunk_id) {
    return (
      <blockquote
        dir="auto"
        className="lit-page max-h-52 overflow-y-auto p-4 font-read text-[0.95rem] leading-relaxed whitespace-pre-wrap"
      >
        {passage.text}
      </blockquote>
    );
  }
  const page = Math.floor(width * (1 + 2 * MARGIN - 0.04));
  const height = page / ratio;
  const top = Math.min(...positions.rects.map((r) => r[1])) * height;
  const bottom = Math.max(...positions.rects.map((r) => r[3])) * height;
  return (
    <div
      ref={box}
      className="lit-page relative overflow-hidden"
      style={{ height: Math.min(HEIGHT, bottom - top + 28) }}
    >
      <div className="absolute" style={{ top: 14 - top, left: -(page - width) / 2 }}>
        {width > 0 && (
          <PdfPage
            documentId={passage.document_id}
            page={positions.page}
            width={page}
            sources={[{ number: 1, label: passage.filename, positions }]}
            active={1}
            color={color}
            onReady={(_, shape) => setRatio(shape)}
            onFail={() => setFailed(passage.chunk_id)}
            onPoint={() => {}}
            onSelect={() => {}}
          />
        )}
      </div>
    </div>
  );
}

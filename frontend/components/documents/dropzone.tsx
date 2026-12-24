"use client";

import { Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";

interface Props {
  onFiles: (files: File[]) => void;
  pending: boolean;
}

export function Dropzone({ onFiles, pending }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        if (!pending) onFiles([...event.dataTransfer.files]);
      }}
      className={`flex flex-wrap items-center justify-between gap-4 rounded-lg border border-dashed p-5 transition-colors ${
        over ? "border-ink bg-raised" : "border-line-strong"
      }`}
    >
      <div>
        <p className="font-medium">Drop PDF or Markdown files here</p>
        <p className="text-sm text-ink-2">Files stay on this computer. Scanned PDFs need text recognition first.</p>
      </div>
      <input
        ref={input}
        type="file"
        multiple
        accept=".pdf,.md,.markdown"
        className="sr-only"
        tabIndex={-1}
        aria-label="Files to upload"
        onChange={(event) => {
          onFiles([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
      <Button variant="primary" pending={pending} icon={<Upload />} onClick={() => input.current?.click()}>
        Choose files
      </Button>
    </div>
  );
}

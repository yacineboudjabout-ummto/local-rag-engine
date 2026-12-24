"use client";

import { RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Empty, ErrorNotice, Loading, Notice, Progress } from "@/components/ui/feedback";
import { PageHeader } from "@/components/ui/layout";
import { useAction } from "@/hooks/use-action";
import { useResource } from "@/hooks/use-resource";
import { api, ApiError } from "@/lib/api";
import { formatBytes, formatCount, plural } from "@/lib/format";
import type { DocumentInfo, RejectedFile } from "@/types";
import { DocumentDetails } from "./document-details";
import { Dropzone } from "./dropzone";

const active = (document: DocumentInfo) => document.status === "queued" || document.status === "processing";

const deleteDocument = async (id: string) => {
  await api.deleteDocument(id);
  return true;
};

function rejectedFiles(error: Error | null): RejectedFile[] {
  const details = error instanceof ApiError ? (error.details as { rejected?: RejectedFile[] } | null) : null;
  return details?.rejected ?? [];
}

function Status({ document }: { document: DocumentInfo }) {
  if (active(document)) {
    const stage = document.stage ?? "waiting";
    return (
      <div className="w-44">
        <p className="mb-1 flex justify-between text-xs text-ink-2">
          <span>{stage.charAt(0).toUpperCase() + stage.slice(1)}</span>
          <span className="tabular-nums">{Math.round(document.progress * 100)}%</span>
        </p>
        <Progress value={document.progress} label={`Indexing ${document.filename}`} />
      </div>
    );
  }
  return document.status === "ready" ? (
    <span className="text-ink-2">Ready</span>
  ) : (
    <span className="text-bad">Failed</span>
  );
}

export function Documents() {
  const documents = useResource(api.documents, (list) => list.some(active));
  const [openId, setOpenId] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<DocumentInfo | null>(null);
  const [rejected, setRejected] = useState<RejectedFile[]>([]);
  const upload = useAction(api.upload);
  const remove = useAction(deleteDocument);
  const reindex = useAction(api.reindexDocument);
  const { reload } = documents;

  const onFiles = useCallback(
    async (files: File[]) => {
      if (files.length === 0) return;
      setRejected([]);
      const result = await upload.run(files);
      if (result) setRejected(result.rejected);
      reload();
    },
    [upload, reload],
  );

  const list = documents.data ?? [];
  const opened = list.find((document) => document.id === openId) ?? null;
  const problems = [...rejected, ...rejectedFiles(upload.error)];
  const chunkTotal = list.reduce((sum, document) => sum + document.chunk_count, 0);

  return (
    <>
      <PageHeader
        title="Documents"
        description={
          list.length
            ? `${plural(list.length, "document")} with ${plural(chunkTotal, "searchable chunk")}`
            : "Everything here can be searched and cited."
        }
      />
      <div className="space-y-4">
        <Dropzone onFiles={onFiles} pending={upload.pending} />
        {problems.map((file) => (
          <Notice key={file.filename} tone="warn">
            <span className="font-medium">{file.filename}</span> was not added. {file.message}
          </Notice>
        ))}
        {problems.length === 0 && <ErrorNotice error={upload.error} />}
        <ErrorNotice error={documents.error ?? reindex.error} />
        {documents.loading && <Loading />}
        {documents.data && list.length === 0 && (
          <Empty title="No documents yet">
            Add your own files, or load the example library with{" "}
            <code className="font-mono text-ink">make examples</code>.
          </Empty>
        )}
        {list.length > 0 && (
          <div className="relative overflow-x-auto rounded-lg bg-surface">
            <table className="w-full min-w-[44rem] text-sm">
              <thead className="text-left text-ink-2">
                <tr className="border-b border-line">
                  <th className="px-5 py-3 font-medium">Name</th>
                  <th className="px-3 py-3 text-right font-medium">Pages</th>
                  <th className="px-3 py-3 text-right font-medium">Chunks</th>
                  <th className="px-3 py-3 text-right font-medium">Size</th>
                  <th className="px-3 py-3 font-medium">Status</th>
                  <th className="px-5 py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {list.map((document) => (
                  <tr key={document.id} className="border-b border-line align-top last:border-0">
                    <td className="max-w-md px-5 py-3">
                      <button
                        type="button"
                        className="text-left font-medium break-all underline-offset-4 hover:underline"
                        onClick={() => setOpenId(document.id)}
                      >
                        {document.filename}
                      </button>
                      {document.title && <p className="text-xs text-ink-2">{document.title}</p>}
                      {document.error && <p className="mt-1 text-xs text-bad">{document.error}</p>}
                    </td>
                    <td className="px-3 py-3 text-right">{document.page_count ?? ""}</td>
                    <td className="px-3 py-3 text-right">{formatCount(document.chunk_count)}</td>
                    <td className="px-3 py-3 text-right whitespace-nowrap">{formatBytes(document.size_bytes)}</td>
                    <td className="px-3 py-3">
                      <Status document={document} />
                    </td>
                    <td className="px-5 py-2">
                      <div className="flex justify-end gap-1">
                        <Button
                          variant="quiet"
                          className="px-2"
                          disabled={active(document)}
                          aria-label={`Reindex ${document.filename}`}
                          title="Reindex"
                          icon={<RefreshCw />}
                          onClick={async () => {
                            await reindex.run(document.id);
                            reload();
                          }}
                        />
                        <Button
                          variant="quiet"
                          className="px-2"
                          disabled={active(document)}
                          aria-label={`Delete ${document.filename}`}
                          title="Delete"
                          icon={<Trash2 />}
                          onClick={() => setDeleting(document)}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Dialog open={opened !== null} onClose={() => setOpenId(null)} title={opened?.filename ?? ""} placement="side">
        {opened && <DocumentDetails key={opened.id} document={opened} />}
      </Dialog>

      <Dialog
        open={deleting !== null}
        title="Delete this document?"
        onClose={() => {
          setDeleting(null);
          remove.clearError();
        }}
      >
        <p className="text-sm">
          <span className="font-medium break-all">{deleting?.filename}</span> and its{" "}
          {plural(deleting?.chunk_count ?? 0, "chunk")} will be removed from this library. Your original file is not
          touched.
        </p>
        <div className="mt-3">
          <ErrorNotice error={remove.error} />
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={() => setDeleting(null)}>Keep it</Button>
          <Button
            variant="danger"
            pending={remove.pending}
            onClick={async () => {
              if (!deleting) return;
              const deleted = await remove.run(deleting.id);
              reload();
              if (deleted) setDeleting(null);
            }}
          >
            Delete
          </Button>
        </div>
      </Dialog>
    </>
  );
}

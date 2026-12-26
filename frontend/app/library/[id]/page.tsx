import type { Metadata } from "next";
import { DocumentView } from "@/components/library/document-view";

export const metadata: Metadata = { title: "Document" };

export default async function Page({ params }: PageProps<"/library/[id]">) {
  const { id } = await params;
  return <DocumentView id={id} />;
}

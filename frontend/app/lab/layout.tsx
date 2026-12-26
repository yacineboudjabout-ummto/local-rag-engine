import type { ReactNode } from "react";
import { LabPage } from "@/components/lab/lab-page";

export default function Layout({ children }: { children: ReactNode }) {
  return <LabPage>{children}</LabPage>;
}

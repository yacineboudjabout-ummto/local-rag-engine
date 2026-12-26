import type { Metadata } from "next";
import { Bench } from "@/components/lab/bench";

export const metadata: Metadata = { title: "Lab" };

export default function Page() {
  return <Bench />;
}

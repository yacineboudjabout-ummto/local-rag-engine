import type { Metadata } from "next";
import { Benchmarks } from "@/components/runs/benchmarks";

export const metadata: Metadata = { title: "Benchmarks" };

export default function Page() {
  return <Benchmarks />;
}

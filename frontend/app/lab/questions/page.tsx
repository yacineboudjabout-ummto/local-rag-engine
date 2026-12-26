import type { Metadata } from "next";
import { TestQuestions } from "@/components/lab/test-questions";

export const metadata: Metadata = { title: "Test questions" };

export default function Page() {
  return <TestQuestions />;
}

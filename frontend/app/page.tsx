import { Suspense } from "react";
import { Ask } from "@/components/ask/ask";

export default function Page() {
  // The conversation is in the address, which is known only per request.
  return (
    <Suspense>
      <Ask />
    </Suspense>
  );
}

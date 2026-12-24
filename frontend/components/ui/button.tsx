import { LoaderCircle } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

const VARIANTS = {
  primary: "bg-ink text-plane hover:bg-ink/85",
  secondary: "border border-line-strong hover:bg-raised",
  quiet: "text-ink-2 hover:bg-raised hover:text-ink",
  danger: "border border-bad/60 text-bad hover:bg-bad/10",
};

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof VARIANTS;
  pending?: boolean;
  icon?: ReactNode;
}

export function Button({ variant = "secondary", pending, icon, children, className = "", disabled, ...rest }: Props) {
  return (
    <button
      type="button"
      disabled={disabled || pending}
      className={`inline-flex h-9 shrink-0 items-center justify-center gap-2 rounded-md px-3 text-sm font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50 [&_svg]:size-4 ${VARIANTS[variant]} ${className}`}
      {...rest}
    >
      {pending ? <LoaderCircle className="animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

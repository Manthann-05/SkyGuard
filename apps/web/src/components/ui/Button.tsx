import type { ButtonHTMLAttributes, ReactNode } from "react";

export type ButtonVariant = "primary" | "secondary" | "fault" | "weather" | "clear";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  children: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary: "bg-isobar text-white",
  secondary: "bg-chart text-ink",
  fault: "bg-warm-front text-white",
  weather: "bg-occluded text-white",
  clear: "bg-clear text-white",
};

export function Button({
  variant = "primary",
  type = "button",
  className = "",
  disabled,
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled}
      className={[
        "sg-btn-shadow inline-flex min-h-[44px] items-center justify-center gap-2",
        "rounded-[6px] border-2 border-ink px-5 py-2.5 text-sm font-semibold tracking-wide",
        "transition-transform duration-100 ease-out",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-isobar",
        "disabled:cursor-not-allowed disabled:opacity-50",
        VARIANT_CLASSES[variant],
        className,
      ].join(" ")}
      {...props}
    >
      {children}
    </button>
  );
}

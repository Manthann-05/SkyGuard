import type { ReactNode } from "react";
import { SkyGuardShell } from "@/components/SkyGuardShell";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return <SkyGuardShell>{children}</SkyGuardShell>;
}

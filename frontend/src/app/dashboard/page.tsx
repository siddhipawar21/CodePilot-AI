"use client";

import React from "react";
import { useRouter } from "next/navigation";
import DashboardWorkspace from "@/components/DashboardWorkspace";

export default function DashboardPage() {
  const router = useRouter();
  return (
    <DashboardWorkspace
      initialTab="overview"
      onBackToLanding={() => router.push("/")}
    />
  );
}

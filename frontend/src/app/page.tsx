"use client";

import React, { useState, useEffect } from "react";
import LandingView from "@/components/LandingView";
import DashboardWorkspace from "@/components/DashboardWorkspace";
import { api } from "@/lib/api";

export default function HomePage() {
  const [viewMode, setViewMode] = useState<"landing" | "workspace">("landing");
  const [initialTab, setInitialTab] = useState<string>("overview");
  const [analyzing, setAnalyzing] = useState(false);
  const [backendHealthy, setBackendHealthy] = useState(false);
  const [indexedCount, setIndexedCount] = useState(1);

  useEffect(() => {
    api
      .getHealth()
      .then((res) => {
        setBackendHealthy(res.status === "healthy");
        setIndexedCount(res.indexed_repositories || 1);
      })
      .catch(() => setBackendHealthy(false));
  }, []);

  const handleAnalyzeFromLanding = async (url: string) => {
    setAnalyzing(true);
    try {
      await api.analyzeRepository(url, 100);
      setInitialTab("repositories");
      setViewMode("workspace");
    } finally {
      setAnalyzing(false);
    }
  };

  if (viewMode === "workspace") {
    return (
      <DashboardWorkspace
        initialTab={initialTab}
        onBackToLanding={() => setViewMode("landing")}
      />
    );
  }

  return (
    <LandingView
      onAnalyzeRepo={handleAnalyzeFromLanding}
      onEnterWorkspace={(tab) => {
        setInitialTab(tab || "overview");
        setViewMode("workspace");
      }}
      analyzing={analyzing}
      backendHealthy={backendHealthy}
      indexedCount={indexedCount}
    />
  );
}

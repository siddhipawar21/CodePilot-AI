export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const API_V1_URL = `${API_BASE_URL}/api/v1`;

export interface CitationItem {
  chunk_uid?: string;
  file_path: string;
  language?: string;
  symbol_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  snippet: string;
  relevance_score?: number;
  formatted_citation?: string;
}

export interface RepositoryItem {
  id: number;
  name: string;
  owner: string;
  full_name: string;
  url: string;
  description: string;
  default_branch: string;
  latest_commit_sha: string;
  primary_language: string;
  languages: Record<string, number>;
  frameworks: string[];
  branches: Array<{ name: string; commit_sha: string }>;
  size_kb: number;
  file_count: number;
  chunk_count: number;
  open_issues_count: number;
  stars_count: number;
  important_files: string[];
  folder_tree?: FolderTreeNode[];
  status: string;
  error_message?: string | null;
  last_indexed_at?: string | null;
  last_synced_at?: string | null;
}

export interface FolderTreeNode {
  name: string;
  path: string;
  type: "file" | "directory";
  children?: FolderTreeNode[];
}

async function requestJson<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_V1_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
  });
  if (!res.ok) {
    let errDetail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      errDetail = errBody.detail || errBody.message || errDetail;
    } catch {
      // ignore json parse error
    }
    throw new Error(errDetail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => requestJson<any>("/health"),
  getSettings: () => requestJson<any>("/settings"),
  testOpenAIConnectivity: (prompt?: string) =>
    prompt
      ? requestJson<any>("/ai/test", {
          method: "POST",
          body: JSON.stringify({ prompt }),
        })
      : requestJson<any>("/ai/test"),
  getOverview: () => requestJson<any>("/repositories/overview"),
  listRepositories: () => requestJson<{ repositories: RepositoryItem[] }>("/repositories"),
  getRepository: (repoId: number) => requestJson<RepositoryItem>(`/repositories/${repoId}`),
  analyzeRepository: (url: string, maxFiles = 100) =>
    requestJson<{ repository: RepositoryItem; job: any }>("/repositories/analyze", {
      method: "POST",
      body: JSON.stringify({ url, max_files: maxFiles }),
    }),
  listRepositoryFiles: (repoId: number, role?: string) =>
    requestJson<{ repository_id: number; files: any[] }>(
      `/repositories/${repoId}/files${role ? `?role=${encodeURIComponent(role)}` : ""}`
    ),
  getFileContent: (repoId: number, filePath: string, startLine?: number, endLine?: number) => {
    const params = new URLSearchParams({ file_path: filePath });
    if (startLine) params.set("start_line", String(startLine));
    if (endLine) params.set("end_line", String(endLine));
    return requestJson<any>(`/repositories/${repoId}/file-content?${params.toString()}`);
  },
  getRepositoryJobs: (repoId: number) => requestJson<{ jobs: any[] }>(`/repositories/${repoId}/jobs`),
  getQualityAnalysis: (repoId: number) => requestJson<any>(`/repositories/${repoId}/quality`),

  // Chat & RAG Evaluation
  askQuestion: (payload: {
    repository_id: number;
    question: string;
    conversation_id?: number;
    file_path_filter?: string;
    language_filter?: string;
  }) =>
    requestJson<any>("/chat/ask", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getConversations: (repoId: number) => requestJson<{ conversations: any[] }>(`/chat/conversations/${repoId}`),
  getEvaluation: (repoId: number) => requestJson<any>(`/chat/evaluate/${repoId}`),
  runEvaluation: (repoId: number) =>
    requestJson<any>(`/chat/evaluate/${repoId}`, {
      method: "POST",
    }),

  // Architecture Explorer
  getArchitecture: (repoId: number) => requestJson<any>(`/architecture/${repoId}`),

  // Developer Onboarding
  generateOnboarding: (payload: {
    repository_id: number;
    experience_level: string;
    preferred_language: string;
    area_of_interest: string;
    contribution_type: string;
  }) =>
    requestJson<any>("/onboarding/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listOnboardingGuides: (repoId: number) => requestJson<{ guides: any[] }>(`/onboarding/${repoId}`),

  // TestForge AI
  getTestTargets: (repoId: number) => requestJson<{ repository_id: number; targets: any[] }>(`/testing/${repoId}/targets`),
  getTestCoverage: (repoId: number) => requestJson<any>(`/testing/${repoId}/coverage`),
  generateTests: (payload: {
    repository_id: number;
    file_path: string;
    target_symbol?: string;
    test_type?: string;
    include_failure_simulation?: boolean;
    custom_instructions?: string;
  }) =>
    requestJson<any>("/testing/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  approveTest: (payload: {
    approval_token: string;
    test_code?: string;
    reviewer_note?: string;
    reviewed_by?: string;
  }) =>
    requestJson<any>("/testing/approve", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  rejectTest: (payload: {
    approval_token: string;
    reviewer_note?: string;
    reviewed_by?: string;
  }) =>
    requestJson<any>("/testing/reject", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  executeTests: (payload: {
    repository_id: number;
    file_path: string;
    target_symbol: string;
    test_type: string;
    generated_test_code: string;
    edge_cases_covered: string[];
    developer_approved: boolean;
    approval_token?: string;
  }) =>
    requestJson<any>("/testing/execute", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getRegressionImpact: (payload: { repository_id: number; modified_files: string[] }) =>
    requestJson<any>("/testing/regression-impact", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  auditRepositoryTests: (repoId: number) => requestJson<any>(`/testing/${repoId}/audit-tests`),
  getTestHistory: (repoId: number) => requestJson<{ executions: any[] }>(`/testing/${repoId}/history`),

  // GitHub MCP Tools & Approvals
  listMcpTools: () => requestJson<{ tools: any[] }>("/mcp/tools"),
  invokeMcpTool: (repositoryId: number, toolName: string, args: Record<string, any>) =>
    requestJson<any>("/mcp/invoke", {
      method: "POST",
      body: JSON.stringify({
        repository_id: repositoryId,
        tool_name: toolName,
        arguments: args,
      }),
    }),
  listApprovals: (repoId: number) => requestJson<{ approvals: any[] }>(`/mcp/${repoId}/approvals`),
  submitApprovalDecision: (approvalId: number, decision: "approve" | "reject", reviewerNote = "") =>
    requestJson<any>(`/mcp/approvals/${approvalId}/decision`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        reviewer_note: reviewerNote,
        reviewed_by: "senior-developer",
      }),
    }),
  listMcpLogs: (repoId: number) => requestJson<{ logs: any[] }>(`/mcp/${repoId}/logs`),

  // Change Intelligence / Synchronization
  triggerSync: (repoId: number) =>
    requestJson<any>(`/sync/${repoId}/trigger`, {
      method: "POST",
    }),
  listSyncEvents: (repoId: number) => requestJson<{ events: any[] }>(`/sync/${repoId}/events`),

  // Autonomous Bug Detective
  investigateBug: (payload: {
    repository_id: number;
    mode: string;
    file_paths?: string[];
    target_symbol?: string;
    stack_trace?: string;
    exception_type?: string;
    user_description?: string;
    generate_fixes?: boolean;
    generate_regression_tests?: boolean;
  }) =>
    requestJson<any>("/bug-detective/investigate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBugDetectiveSummary: (repoId: number) =>
    requestJson<any>(`/bug-detective/${repoId}/summary`),

  // Intelligent Code Review Agent & Automated PR Generator (Phase 3)
  conductCodeReview: (payload: {
    repository_id: number;
    mode: string;
    file_path?: string;
    file_paths?: string[];
    diff_text?: string;
    diff_name?: string;
    pr_number?: number;
    custom_content?: string;
  }) =>
    requestJson<any>("/code-review/review", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  generateCodeReviewPR: (payload: {
    repository_id: number;
    title: string;
    target_files: string[];
    commit_message?: string;
    comments_to_fix?: string[];
    custom_diff?: string;
  }) =>
    requestJson<any>("/code-review/generate-pr", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCodeReviewHistory: (repoId: number, limit = 10) =>
    requestJson<any>(`/code-review/${repoId}/history?limit=${limit}`),
  getCodeReviewSummary: (repoId: number) =>
    requestJson<any>(`/code-review/${repoId}/summary`),

  // Phase 5: Repository Change Intelligence & Impact Analysis
  analyzeChangeIntelligence: (payload: {
    repository_id: number;
    source_type: string;
    base_ref?: string;
    head_ref?: string;
    commit_sha?: string;
    pr_number?: number;
    diff_text?: string;
  }) =>
    requestJson<any>("/change-intelligence/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getLatestChangeAnalysis: (repoId: number) =>
    requestJson<any>(`/change-intelligence/${repoId}/latest`),
  getChangeAnalysisHistory: (repoId: number, limit = 15) =>
    requestJson<{ repository_id: number; history: any[]; total_records: number }>(
      `/change-intelligence/${repoId}/history?limit=${limit}`
    ),
  getChangeAnalysisRecord: (recordId: number) =>
    requestJson<any>(`/change-intelligence/record/${recordId}`),
  proposeDocUpdate: (repoId: number, payload: { patch_markdown: string; target_file?: string; summary?: string }) =>
    requestJson<any>(`/change-intelligence/${repoId}/propose-doc-update`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  proposeRegressionPR: (
    repoId: number,
    payload: { title: string; target_file: string; head_branch: string; test_code: string }
  ) =>
    requestJson<any>(`/change-intelligence/${repoId}/propose-regression-pr`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Phase 6: Architecture Intelligence Q&A
  askArchitectureQuestion: (repoId: number, question: string) =>
    requestJson<any>(`/architecture/${repoId}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  // Phase 7: AI Security Auditor
  runSecurityScan: (repositoryId: number) =>
    requestJson<any>("/security/scan", {
      method: "POST",
      body: JSON.stringify({ repository_id: repositoryId }),
    }),
  getLatestSecurityAudit: (repoId: number) =>
    requestJson<{ record: any }>(`/security/${repoId}/latest`),
  getSecurityAuditHistory: (repoId: number, limit = 10) =>
    requestJson<{ history: any[] }>(`/security/${repoId}/history?limit=${limit}`),

  // Phase 8: Developer Onboarding Intelligence
  generateOnboardingGuideV2: (payload: {
    repository_id: number;
    learning_path: string;
    experience_level?: string;
    preferred_language?: string;
    area_of_interest?: string;
    contribution_type?: string;
  }) =>
    requestJson<any>("/onboarding/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  askOnboardingQuestion: (repoId: number, question: string) =>
    requestJson<any>(`/onboarding/${repoId}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  // Phase 9: CodePilot Agent Mode
  createAgentTask: (payload: {
    repository_id: number;
    task_prompt: string;
    target_file_hint?: string;
    use_llm?: boolean;
  }) =>
    requestJson<any>("/agent/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAgentTasks: (repoId: number, limit = 15) =>
    requestJson<{ tasks: any[] }>(`/agent/tasks/${repoId}?limit=${limit}`),
  getAgentTask: (taskId: number) =>
    requestJson<any>(`/agent/task/${taskId}`),
  reviewAgentPatch: (
    taskId: number,
    payload: { decision: "approve" | "reject"; reviewer_note?: string; reviewed_by?: string }
  ) =>
    requestJson<any>(`/agent/task/${taskId}/review-patch`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  applyAgentPatchAndGenerateTests: (taskId: number, approvalToken: string) =>
    requestJson<any>(`/agent/task/${taskId}/apply-and-generate-tests`, {
      method: "POST",
      body: JSON.stringify({ approval_token: approvalToken }),
    }),
  approveAgentTests: (
    taskId: number,
    payload: { decision: "approve" | "reject"; reviewer_note?: string }
  ) =>
    requestJson<any>(`/agent/task/${taskId}/approve-tests`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  executeAgentTests: (taskId: number, testApprovalToken: string) =>
    requestJson<any>(`/agent/task/${taskId}/execute-tests`, {
      method: "POST",
      body: JSON.stringify({ test_approval_token: testApprovalToken }),
    }),
  prepareAgentPR: (
    taskId: number,
    payload: { head_branch?: string; base_branch?: string }
  ) =>
    requestJson<any>(`/agent/task/${taskId}/prepare-pr`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

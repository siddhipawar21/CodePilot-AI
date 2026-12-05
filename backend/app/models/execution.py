from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GitHubAction(Base):
    __tablename__ = "github_actions"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=True, index=True)
    tool_name = Column(String(120), nullable=False, index=True)
    action_type = Column(String(40), nullable=False)  # read, write
    status = Column(String(50), nullable=False, index=True)  # pending_approval, approved, rejected, executed, failed
    payload = Column(JSON, default=dict)
    proposed_changes = Column(JSON, default=dict)
    execution_result = Column(JSON, default=dict)
    error_message = Column(Text, nullable=True)
    requested_by = Column(String(120), default="developer")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    executed_at = Column(DateTime(timezone=True), nullable=True)

    approval_request = relationship(
        "ApprovalRequest", back_populates="github_action", uselist=False, cascade="all, delete-orphan"
    )


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(Integer, primary_key=True, index=True)
    github_action_id = Column(Integer, ForeignKey("github_actions.id", ondelete="CASCADE"), nullable=False, unique=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=True, index=True)
    tool_name = Column(String(120), nullable=False)
    summary = Column(String(500), nullable=False)
    proposed_payload = Column(JSON, nullable=False)
    diff_preview = Column(Text, default="")
    status = Column(String(50), default="pending", index=True)  # pending, approved, rejected
    reviewer_note = Column(Text, default="")
    reviewed_by = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    github_action = relationship("GitHubAction", back_populates="approval_request")


class TestExecution(Base):
    __tablename__ = "test_executions"
    __test__ = False

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    target_file_path = Column(String(600), nullable=False)
    target_symbol = Column(String(255), default="")
    framework = Column(String(60), default="pytest")  # pytest, vitest, jest
    test_type = Column(String(60), default="unit")  # unit, integration, regression
    generated_test_code = Column(Text, nullable=False)
    edge_cases_covered = Column(JSON, default=list)
    approval_status = Column(String(50), default="approved")  # pending, approved, rejected
    execution_status = Column(String(50), default="completed")  # pending, running, passed, failed, error
    total_tests = Column(Integer, default=0)
    passed_tests = Column(Integer, default=0)
    failed_tests = Column(Integer, default=0)
    duration_ms = Column(Float, default=0.0)
    coverage_percent = Column(Float, default=0.0)
    stdout = Column(Text, default="")
    stderr = Column(Text, default="")
    failure_analysis = Column(Text, default="")
    suggested_fix = Column(Text, default="")
    isolated_workspace_path = Column(String(600), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)

    results = relationship("TestResult", back_populates="execution", cascade="all, delete-orphan")


class TestResult(Base):
    __tablename__ = "test_results"
    __test__ = False

    id = Column(Integer, primary_key=True, index=True)
    test_execution_id = Column(Integer, ForeignKey("test_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    test_name = Column(String(255), nullable=False)
    category = Column(String(60), default="unit")  # unit, edge_case, integration, regression
    status = Column(String(40), nullable=False)  # passed, failed, skipped, error
    execution_time_ms = Column(Float, default=0.0)
    error_output = Column(Text, default="")
    suggested_correction = Column(Text, default="")

    execution = relationship("TestExecution", back_populates="results")


class CodeReviewRecord(Base):
    __tablename__ = "code_reviews"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    mode = Column(String(50), nullable=False)  # file, files, diff, pr
    target_summary = Column(String(500), default="")
    quality_score = Column(Float, default=100.0)
    verdict = Column(String(50), default="approved")  # changes_requested, approved_with_suggestions, approved
    total_comments = Column(Integer, default=0)
    critical_count = Column(Integer, default=0)
    high_count = Column(Integer, default=0)
    medium_count = Column(Integer, default=0)
    low_count = Column(Integer, default=0)
    info_count = Column(Integer, default=0)
    comments = Column(JSON, default=list)
    metrics = Column(JSON, default=dict)
    suggested_pr = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class TestCoverageReport(Base):
    __tablename__ = "test_coverage_reports"
    __test__ = False

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    total_functions = Column(Integer, default=0)
    covered_functions = Column(Integer, default=0)
    untested_functions = Column(Integer, default=0)
    estimated_symbol_coverage = Column(Float, default=0.0)
    measured_coverage = Column(Float, nullable=True)
    risk_summary = Column(JSON, default=dict)
    findings = Column(JSON, default=list)
    test_files = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class TestApproval(Base):
    """
    Cryptographic human approval record for TestForge test executions.
    Guarantees:
    - Backend-persisted approval status.
    - Tied to SHA-256 hash of generated test content.
    - Any modification invalidates approval status.
    - Execution without valid approved token is strictly blocked (HTTP 403).
    """
    __tablename__ = "test_approvals"
    __test__ = False

    id = Column(Integer, primary_key=True, index=True)
    approval_token = Column(String(64), unique=True, index=True, nullable=False)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    target_file_path = Column(String(600), nullable=False)
    target_symbol = Column(String(255), default="")
    test_type = Column(String(60), default="unit")
    framework = Column(String(60), default="pytest")
    content_hash = Column(String(64), nullable=False, index=True)
    generated_test_code = Column(Text, nullable=False)
    status = Column(String(50), default="pending", index=True)  # pending, approved, rejected, invalidated, executed
    reviewed_by = Column(String(120), nullable=True)
    reviewer_note = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    executed_at = Column(DateTime(timezone=True), nullable=True)


class ChangeAnalysisRecord(Base):
    """
    Persistent audit record for Phase 5: Repository Change Intelligence & Impact Analysis.
    Captures exact commit references, diff metadata, AST symbol mutations,
    multi-hop dependency impact graphs, deterministic 100-point risk evaluations,
    differential bug scans, test recommendations, doc drift, and AI reports.
    """
    __tablename__ = "change_analysis_records"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    source_type = Column(String(50), default="latest_commit", index=True)  # latest_commit, commit_compare, branch_compare, pull_request, local_uncommitted
    base_commit = Column(String(120), nullable=True, default="")
    target_commit = Column(String(120), nullable=True, default="")
    base_ref = Column(String(120), nullable=True, default="")
    head_ref = Column(String(120), nullable=True, default="")
    pr_number = Column(Integer, nullable=True)
    analysis_timestamp = Column(DateTime(timezone=True), default=utcnow)
    changed_files = Column(JSON, default=list)
    symbol_changes = Column(JSON, default=list)
    impact_graph = Column(JSON, default=dict)
    risk_assessment = Column(JSON, default=dict)
    differential_bugs = Column(JSON, default=list)
    regression_tests = Column(JSON, default=dict)
    documentation_drift = Column(JSON, default=dict)
    generated_report = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class SecurityAuditRecord(Base):
    """
    Persistent record for Phase 7: AI Security Auditor scans.
    Stores deterministic vulnerability findings (with redacted secrets), severity counts,
    security score, and remediation metadata.
    """
    __tablename__ = "security_audit_records"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    security_score = Column(Float, default=100.0)
    risk_level = Column(String(30), default="low")  # low, medium, high, critical
    files_scanned = Column(Integer, default=0)
    total_findings = Column(Integer, default=0)
    critical_count = Column(Integer, default=0)
    high_count = Column(Integer, default=0)
    medium_count = Column(Integer, default=0)
    low_count = Column(Integer, default=0)
    findings = Column(JSON, default=list)
    category_breakdown = Column(JSON, default=dict)
    dependency_advisories = Column(JSON, default=list)
    summary = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AgentTaskRecord(Base):
    """
    Persistent task record for Phase 9: CodePilot Agent Mode.
    Tracks end-to-end autonomous engineering workflow from natural language request
    through RAG context, plan, multi-file patch diff, cryptographic human approval,
    isolated workspace application, TestForge regression testing, and MCP PR preparation.
    """
    __tablename__ = "agent_tasks"

    id = Column(Integer, primary_key=True, index=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    task_prompt = Column(Text, nullable=False)
    status = Column(String(60), default="patch_proposed", index=True)
    # States: patch_proposed, patch_approved, patch_rejected, applied_isolated,
    #         tests_generated, tests_executed, pr_proposed, completed, failed
    current_step = Column(Integer, default=1)
    steps_log = Column(JSON, default=list)
    retrieved_context = Column(JSON, default=list)
    architecture_context = Column(JSON, default=dict)
    implementation_plan = Column(JSON, default=list)
    risks = Column(JSON, default=list)
    affected_files = Column(JSON, default=list)
    proposed_patches = Column(JSON, default=list)  # [{file_path, action, original_content, patched_content, unified_diff, rationale}]
    combined_diff = Column(Text, default="")
    patch_hash = Column(String(64), default="", index=True)
    pre_flight_checks = Column(JSON, default=dict)  # bug_detective & code_review findings on patch
    isolated_workspace_path = Column(String(600), default="")
    generated_test_info = Column(JSON, default=dict)  # test_approval_token, test_code, target_file, status
    test_execution_result = Column(JSON, default=dict)
    mcp_pr_proposal = Column(JSON, default=dict)
    final_summary = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    patch_approval = relationship(
        "AgentPatchApproval", back_populates="agent_task", uselist=False, cascade="all, delete-orphan"
    )


class AgentPatchApproval(Base):
    """
    Cryptographic human approval record for CodePilot Agent Mode patches.
    Binds developer approval strictly to the exact SHA-256 hash of the proposed multi-file patch.
    Any modification to patch content invalidates approval.
    """
    __tablename__ = "agent_patch_approvals"

    id = Column(Integer, primary_key=True, index=True)
    agent_task_id = Column(Integer, ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False, unique=True)
    repository_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True)
    approval_token = Column(String(64), unique=True, index=True, nullable=False)
    patch_hash = Column(String(64), nullable=False, index=True)
    status = Column(String(50), default="pending", index=True)  # pending, approved, rejected, invalidated, applied
    reviewed_by = Column(String(120), nullable=True)
    reviewer_note = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    applied_at = Column(DateTime(timezone=True), nullable=True)

    agent_task = relationship("AgentTaskRecord", back_populates="patch_approval")






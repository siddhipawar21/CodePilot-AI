"""
CodePilot AI — Master Change Intelligence Orchestrator Service
==============================================================
Orchestrates the entire Phase 5 pipeline:
1. Ingests changes across 5 sources via GitDiffEngine.
2. Extracts Tree-sitter AST symbol diffs via SymbolDiffEngine.
3. Computes multi-hop call graphs and blast radius via DependencyImpactAnalyzer.
4. Calculates deterministic 100-point risk score via DeterministicRiskScorer.
5. Runs differential bug analysis via DifferentialBugScanner.
6. Recommends regression test suites via RegressionTestSelector.
7. Detects documentation drift via DocumentationDriftAnalyzer.
8. Generates the comprehensive 10-section AI change report via ChangeReportGenerator.
9. Persists complete audit record into `change_analysis_records` database table.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.change_intelligence.diff_engine import ChangeSet, git_diff_engine
from app.change_intelligence.differential_bug_scanner import differential_bug_scanner
from app.change_intelligence.doc_drift_analyzer import documentation_drift_analyzer
from app.change_intelligence.impact_analyzer import dependency_impact_analyzer
from app.change_intelligence.report_generator import change_report_generator
from app.change_intelligence.risk_scorer import deterministic_risk_scorer
from app.change_intelligence.symbol_diff import symbol_diff_engine
from app.change_intelligence.test_selector import regression_test_selector
from app.core.logging import logger
from app.models.execution import ChangeAnalysisRecord
from app.models.repository import Repository


class ChangeIntelligenceService:
    """Master orchestrator for repository change intelligence and impact analysis."""

    async def analyze_changes(
        self,
        db: Session,
        repository: Repository,
        source_type: str = "latest_commit",
        base_ref: Optional[str] = None,
        head_ref: Optional[str] = None,
        commit_sha: Optional[str] = None,
        pr_number: Optional[int] = None,
        diff_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executes end-to-end repository change analysis and persists results.
        """
        logger.info(f"Starting Change Intelligence analysis for {repository.full_name} (source: {source_type})")

        # 1. Ingest Changes (Diff Engine)
        change_set: ChangeSet = await git_diff_engine.ingest_changes(
            db=db,
            repository=repository,
            source_type=source_type,
            base_ref=base_ref,
            head_ref=head_ref,
            commit_sha=commit_sha,
            pr_number=pr_number,
            diff_text=diff_text,
        )

        # 2. Extract AST Symbol Diffs
        symbol_diffs = []
        for cf in change_set.files:
            sd = symbol_diff_engine.diff_changed_file(cf)
            symbol_diffs.append(sd)

        # 3. Dependency Impact Analysis
        impact = dependency_impact_analyzer.analyze_impact(
            db=db,
            repository=repository,
            symbol_diffs=symbol_diffs,
        )

        # 4. Deterministic Risk Assessment
        risk = deterministic_risk_scorer.evaluate_risk(
            change_set=change_set,
            symbol_diffs=symbol_diffs,
            impact=impact,
            measured_coverage=None,
        )

        # 5. Differential Bug Detection
        diff_bugs = differential_bug_scanner.scan_changes(change_set)

        # 6. Regression Test Selection
        regression = regression_test_selector.select_regression_tests(
            db=db,
            repository=repository,
            symbol_diffs=symbol_diffs,
            impact=impact,
        )

        # 7. Documentation Drift Analysis
        doc_drift = documentation_drift_analyzer.analyze_drift(
            db=db,
            repository=repository,
            change_set=change_set,
            symbol_diffs=symbol_diffs,
        )

        # 8. AI Change Report Synthesis
        report = change_report_generator.generate_report(
            repository_name=repository.full_name,
            change_set=change_set,
            symbol_diffs=symbol_diffs,
            impact=impact,
            risk=risk,
            differential_bugs=diff_bugs,
            regression_tests=regression,
            doc_drift=doc_drift,
        )

        # 9. Database Persistence (ChangeAnalysisRecord)
        analysis_record = ChangeAnalysisRecord(
            repository_id=repository.id,
            source_type=source_type,
            base_commit=change_set.base_ref,
            target_commit=change_set.head_ref,
            base_ref=base_ref or repository.default_branch or "main",
            head_ref=head_ref or repository.latest_commit_sha or "HEAD",
            pr_number=pr_number,
            analysis_timestamp=datetime.now(timezone.utc),
            changed_files=[f.to_dict() for f in change_set.files],
            symbol_changes=[sd.to_dict() for sd in symbol_diffs],
            impact_graph=impact.to_dict(),
            risk_assessment=risk.to_dict(),
            differential_bugs=[b.to_dict() for b in diff_bugs.findings],
            regression_tests=regression.to_dict(),
            documentation_drift=doc_drift.to_dict(),
            generated_report=report.to_dict(),
        )

        db.add(analysis_record)
        db.commit()
        db.refresh(analysis_record)

        return {
            "record_id": analysis_record.id,
            "repository_id": repository.id,
            "repository_name": repository.full_name,
            "source_type": source_type,
            "base_ref": change_set.base_ref,
            "head_ref": change_set.head_ref,
            "analysis_timestamp": analysis_record.analysis_timestamp.isoformat(),
            "change_set": change_set.to_dict(),
            "symbol_diffs": [sd.to_dict() for sd in symbol_diffs],
            "impact_graph": impact.to_dict(),
            "risk_assessment": risk.to_dict(),
            "differential_bugs": diff_bugs.to_dict(),
            "regression_tests": regression.to_dict(),
            "documentation_drift": doc_drift.to_dict(),
            "generated_report": report.to_dict(),
        }

    def get_latest_analysis(self, db: Session, repository_id: int) -> Optional[Dict[str, Any]]:
        record = (
            db.query(ChangeAnalysisRecord)
            .filter(ChangeAnalysisRecord.repository_id == repository_id)
            .order_by(ChangeAnalysisRecord.id.desc())
            .first()
        )
        if not record:
            return None
        return self._record_to_dict(record)

    def list_history(self, db: Session, repository_id: int, limit: int = 15) -> List[Dict[str, Any]]:
        records = (
            db.query(ChangeAnalysisRecord)
            .filter(ChangeAnalysisRecord.repository_id == repository_id)
            .order_by(ChangeAnalysisRecord.id.desc())
            .limit(limit)
            .all()
        )
        return [self._record_to_dict(r) for r in records]

    def get_record(self, db: Session, record_id: int) -> Optional[Dict[str, Any]]:
        record = db.query(ChangeAnalysisRecord).filter(ChangeAnalysisRecord.id == record_id).first()
        if not record:
            return None
        return self._record_to_dict(record)

    def _record_to_dict(self, record: ChangeAnalysisRecord) -> Dict[str, Any]:
        return {
            "record_id": record.id,
            "repository_id": record.repository_id,
            "source_type": record.source_type,
            "base_commit": record.base_commit,
            "target_commit": record.target_commit,
            "base_ref": record.base_ref,
            "head_ref": record.head_ref,
            "pr_number": record.pr_number,
            "analysis_timestamp": record.analysis_timestamp.isoformat() if record.analysis_timestamp else "",
            "changed_files": record.changed_files or [],
            "symbol_changes": record.symbol_changes or [],
            "impact_graph": record.impact_graph or {},
            "risk_assessment": record.risk_assessment or {},
            "differential_bugs": record.differential_bugs or [],
            "regression_tests": record.regression_tests or {},
            "documentation_drift": record.documentation_drift or {},
            "generated_report": record.generated_report or {},
        }


change_intelligence_service = ChangeIntelligenceService()

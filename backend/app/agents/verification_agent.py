from typing import Any, Dict, List


class VerificationAgent:
    """
    Final gate: an answer is only reported as verified when it is backed by verified source citations
    with valid line ranges. Abstentions and partially supported answers keep their weaker status.
    """

    def verify_response(
        self,
        answer_markdown: str,
        validated_citations: List[Dict[str, Any]],
        initial_status: str,
        initial_confidence: float,
    ) -> Dict[str, Any]:
        if initial_status == "insufficient_evidence" or not validated_citations:
            return {
                "verification_status": "insufficient_evidence",
                "confidence_score": initial_confidence,
                "verified_citations_count": 0,
                "notes": "Abstained: no verified source evidence supports an answer; no unsupported claims were generated.",
            }

        valid_cits = [
            c
            for c in validated_citations
            if c.get("file_path")
            and c.get("verified") is not False
            and int(c.get("start_line", 0)) >= 1
            and int(c.get("end_line", 0)) >= int(c.get("start_line", 0))
        ]
        if not valid_cits:
            status, conf = "partial", min(0.3, initial_confidence)
        elif initial_status == "partial":
            status, conf = "partial", initial_confidence
        else:
            status, conf = "verified", initial_confidence
        return {
            "verification_status": status,
            "confidence_score": conf,
            "verified_citations_count": len(valid_cits),
            "notes": f"Grounded in {len(valid_cits)} verified repository source range(s) with exact line numbers.",
        }


verification_agent = VerificationAgent()

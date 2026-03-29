import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from dotenv import load_dotenv
from .models import AnalyzeRequest, AnalyzeIssueResponse, AnalyzeNotIssueResponse, IssueExtract
from . import llm
from .dedupe import find_duplicates, search_local_candidates
from libs.logging_setup import configure_logger
import uuid
from libs.redact import redact

logger = configure_logger()

load_dotenv()

app = FastAPI(default_response_class=JSONResponse)


NON_ISSUE_HINTS = [
    "feature request", "idea", "proposal", "research", "investigate", "how do i",
    "how to", "question", "analytics", "report", "dashboard request",
]


@app.post("/analyze", response_model=AnalyzeIssueResponse | AnalyzeNotIssueResponse)
async def analyze(req: AnalyzeRequest, force_llm: bool = False):
    requirement = (req.requirement or "").strip()
    req_id = str(uuid.uuid4())
    logger.info('request.start', extra={'extra': {'req_id': req_id, 'force_llm': force_llm, 'preview': redact(requirement)[:120]}})
    if not requirement:
        raise HTTPException(status_code=400, detail="requirement must be non-empty")

    enable_heur = os.getenv("ENABLE_HEURISTICS", "true").lower() in ("1", "true", "yes")
    if enable_heur and not force_llm:
        # Quick heuristic: obvious not-issues
        for hint in NON_ISSUE_HINTS:
            if hint in requirement.lower():
                return AnalyzeNotIssueResponse(classification='not_issue', reason=f"Detected non-issue hint: {hint}")

    # RAG: retrieve top-20 local candidates before classify
    local_base = os.getenv("LOCAL_TICKET_BASE_URL", "").strip()
    candidates = []
    try:
        if local_base:
            items = await search_local_candidates(requirement[:128], local_base)
            candidates = items[:20]
    except Exception as e:
        logger.error('rag.retrieve.error', extra={'extra': {'error': str(e)}})

    # LLM decide with context (issue vs not, duplicates)
    try:
        client = llm.get_openai_client()
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        decide = llm.analyze_with_context(client, requirement, candidates, model=model)
    except Exception as e:
        degraded = True
        logger.error('llm.context_decide.error', extra={'extra': {'error': str(e)}})
        decide = {"label": "issue", "duplicate_indices": [], "reason": str(e)}

    if decide.get('label') != 'issue':
        return AnalyzeNotIssueResponse(classification='not_issue', reason=decide.get('reason', 'classified as not issue'))

    # Map duplicate indices to response format (system=local)
    dupes = []
    for i in decide.get('duplicate_indices', []):
        if 0 <= i < len(candidates):
            it = candidates[i]
            dupes.append({
                'system': 'local',
                'id': str(it.get('id') or it.get('key') or it.get('uid') or ''),
                'url': it.get('url') or it.get('html_url') or it.get('webUrl'),
                'title': it.get('title') or it.get('name') or 'Untitled',
                'score': 0.85,
                'snippet': (it.get('description') or '')[:240],
            })
    if dupes:
        # If duplicates found, short-circuit with classification issue and duplicates
        return AnalyzeIssueResponse(
            extracted=IssueExtract(title=requirement[:80], category='bug', priority='P2'),
            generated_description=f'# {requirement[:80]}',
            duplicates=dupes,
            confidence=0.8 if not degraded else 0.6,
            degraded=degraded,
        )

    # LLM setup
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")
    emb_model = os.getenv("EMBEDDINGS_MODEL", "text-embedding-3-large")
    degraded = False
    try:
        client = llm.get_openai_client()
        classification = llm.classify_requirement(client, requirement, model=model)
    except Exception as e:
        degraded = True
        classification = {"label": "issue", "reason": f"LLM unavailable, defaulting to issue: {e}"}

    if classification.get("label") != "issue":
        return AnalyzeNotIssueResponse(classification='not_issue', reason=classification.get("reason", "classified as not issue"))

    # Extract structured fields
    try:
        extracted_dict = llm.extract_issue_fields(client, requirement, model=model)
    except Exception as e:
        degraded = True
        # Fallback minimal extraction
        extracted_dict = {
            "title": requirement[:80],
            "category": "bug",
            "priority": "P2",
            "impact": None,
            "components": [],
            "environment": None,
            "steps": [],
            "expected": None,
            "actual": None,
            "tags": [],
        }

    extracted = IssueExtract(**extracted_dict)

    # Generate description
    try:
        description = llm.generate_issue_description(client, extracted.model_dump(), model=model)
    except Exception as e:
        degraded = True
        description = (
            f"# {extracted.title}\n\n"
            f"## Summary\n{extracted.title}\n\n"
            f"## Impact\n{extracted.impact or 'Unspecified'}\n\n"
            f"## Environment\n{extracted.environment or 'N/A'}\n\n"
            f"## Steps to Reproduce\n- " + "\n- ".join(extracted.steps or ['N/A']) + "\n\n"
            f"## Expected\n{extracted.expected or 'N/A'}\n\n"
            f"## Actual\n{extracted.actual or 'N/A'}\n"
        )

    # Duplicate search (local HTTP fallback)
    local_base = os.getenv("LOCAL_TICKET_BASE_URL", "").strip()
    try:
        duplicates = await find_duplicates(requirement, local_base, client, emb_model) if local_base else []
    except Exception:
        duplicates = []
        degraded = True

    logger.info('request.completed', extra={'extra': {'req_id': req_id, 'degraded': degraded}})
    return AnalyzeIssueResponse(
        extracted=extracted,
        generated_description=description,
        duplicates=duplicates,
        confidence=0.9 if not degraded else 0.6,
        degraded=degraded,
    )

import os
from typing import Any, Dict
from openai import OpenAI

import time
from libs.logging_setup import configure_logger
logger = configure_logger()

def get_openai_client() -> OpenAI:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")
    return OpenAI(api_key=api_key)


def classify_requirement(client: OpenAI, requirement: str, model: str) -> Dict[str, Any]:
    system = (
        "You are a senior SRE/PM triager. Classify input as ISSUE or NOT_ISSUE. "
        "Return strict JSON: {\"label\": \"issue|not_issue\", \"reason\": \"...\"}."
    )
    user = requirement
    start = time.time();
    resp = client.chat.completions.create(
        model=model,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    content = resp.choices[0].message.content
    import json
    out = json.loads(content)
    logger.info("llm.classify.completed", extra={"extra": {"model": model, "latency_ms": int((time.time()-start)*1000), "label": out.get('label')}})
    return out


essential_extract_schema = (
    "Return strict JSON for extracted fields with defaults when absent. "
    "Schema: {title:str, category:str, priority:'P0'|'P1'|'P2'|'P3', impact?:str, components?:str[], "
    "environment?:str, steps?:str[], expected?:str, actual?:str, tags?:str[]}."
)


def extract_issue_fields(client: OpenAI, requirement: str, model: str) -> Dict[str, Any]:
    system = (
        "You are extracting structured issue fields from a requirement. "
        + essential_extract_schema
    )
    user = requirement
    start = time.time();
    resp = client.chat.completions.create(
        model=model,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    content = resp.choices[0].message.content
    import json
    out = json.loads(content)
    logger.info("llm.extract.completed", extra={"extra": {"model": model, "latency_ms": int((time.time()-start)*1000)}})
    return out


def generate_issue_description(client: OpenAI, extracted: Dict[str, Any], model: str) -> str:
    system = (
        "You write concise, clear issue descriptions with sections. Keep title <= 80 chars. "
        "Return only the markdown body, no JSON."
    )
    user = (
        "Compose a useful issue description using these fields as context. "
        "Sections: Summary, Impact, Scope, Environment, Steps to Reproduce, Expected, Actual.\n" 
        f"Fields: {extracted}"
    )
    start = time.time();
    resp = client.chat.completions.create(
        model=model,
        temperature=0.2,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    out = resp.choices[0].message.content
    logger.info("llm.generate.completed", extra={"extra": {"model": model, "latency_ms": int((time.time()-start)*1000), "length": len(out or '')}})
    return out


def analyze_with_context(client: OpenAI, requirement: str, candidates: list[dict], model: str) -> dict:
    system = (
        "You are a triage expert. Given a new requirement and a set of existing issues, "
        "decide: (1) whether the requirement is an ISSUE or NOT_ISSUE, and (2) which "
        "existing issues (if any) are duplicates of the requirement. Return strict JSON: "
        "{\"label\": \"issue|not_issue\", \"reason\": \"...\", \"duplicate_indices\": number[]} where duplicate_indices are 0-based indexes into the provided candidates list."
    )
    # Minimize tokens: send compact candidates
    compact = [
        {
            'idx': i,
            'id': str(c.get('id') or c.get('key') or c.get('uid') or ''),
            'title': (c.get('title') or c.get('name') or '')[:160],
            'snippet': (c.get('description') or '')[:300],
        } for i, c in enumerate(candidates)
    ]
    import json as _json
    user = (
        "Requirement:\n"
        f"{requirement}\n\n"
        "Existing issues (compact JSON list):\n"
        f"{_json.dumps(compact, ensure_ascii=False)}"
    )
    resp = client.chat.completions.create(
        model=model,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    content = resp.choices[0].message.content
    import json, time
    out = json.loads(content)
    logger.info("llm.context_decide.completed", extra={"extra": {"model": model}})
    # Normalize
    out['duplicate_indices'] = [int(i) for i in out.get('duplicate_indices', []) if isinstance(i, int) or (isinstance(i, str) and i.isdigit())]
    return out

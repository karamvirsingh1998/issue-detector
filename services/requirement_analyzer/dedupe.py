import os
from typing import List, Dict, Any
import httpx
import numpy as np
from openai import OpenAI
from libs.logging_setup import configure_logger
import time
logger = configure_logger()


def embed_texts(client: OpenAI, texts: List[str], model: str) -> np.ndarray:
    if not texts:
        return np.zeros((0, 1536), dtype=np.float32)
    resp = client.embeddings.create(model=model, input=texts)
    vecs = [d.embedding for d in resp.data]
    return np.array(vecs, dtype=np.float32)


def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape[0] == 0 or b.shape[0] == 0:
        return 0.0
    na = a / (np.linalg.norm(a) + 1e-9)
    nb = b / (np.linalg.norm(b) + 1e-9)
    return float(np.clip(np.dot(na, nb), -1.0, 1.0))


async def search_local_candidates(query: str, base_url: str) -> List[Dict[str, Any]]:
    # Fallback simple search: GET /api/issues?search=... (assumed)
    # If the API differs, this will still fail gracefully.
    safe_q = httpx.QueryParams({'q': query}).get('q') or ''
    url = base_url.rstrip('/') + f"/api/issues?search={safe_q}"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(url)
            if r.status_code != 200:
                return []
            data = r.json()
            # Expect list of issues with id, title, description
            if isinstance(data, dict) and 'issues' in data:
                return data['issues']
            if isinstance(data, list):
                return data
            return []
    except Exception:
        return []


def to_duplicate(system: str, item: Dict[str, Any], score: float) -> Dict[str, Any]:
    return {
        'system': system,
        'id': str(item.get('id') or item.get('key') or item.get('uid') or ''),
        'url': item.get('url') or item.get('html_url') or item.get('webUrl'),
        'title': item.get('title') or item.get('name') or 'Untitled',
        'score': float(max(0.0, min(1.0, score))),
        'snippet': (item.get('description') or '')[:240],
    }


async def find_duplicates(requirement: str, local_base_url: str, openai_client: OpenAI, emb_model: str) -> List[Dict[str, Any]]:
    start_all = time.time()
    # Local candidates (HTTP fallback). MCP integration can replace this call later.
    local_items = await search_local_candidates(requirement[:128], local_base_url) if local_base_url else []
    logger.info('rag.retrieve.local', extra={'extra': {'count': len(local_items)}})

    # Compute embedding of requirement and candidates (title+desc)
    texts = [requirement]
    cand_texts = []
    for it in local_items:
        title = it.get('title') or ''
        desc = it.get('description') or ''
        cand_texts.append((it, f"{title}\n\n{desc}".strip()))
    texts.extend([t for _, t in cand_texts])

    if len(texts) <= 1:
        return []

    t0 = time.time(); embs = embed_texts(openai_client, texts, emb_model); logger.info('rag.embed.completed', extra={'extra': {'model': emb_model, 'latency_ms': int((time.time()-t0)*1000), 'texts': len(texts)}})
    req_vec = embs[0]
    dupes: List[Dict[str, Any]] = []
    for idx, (item, _) in enumerate(cand_texts, start=1):
        cand_vec = embs[idx]
        score = (cosine_sim(req_vec, cand_vec) + 1) / 2.0  # map [-1,1] -> [0,1]
        if score >= 0.5:
            dupes.append(to_duplicate('local', item, score))
    dupes.sort(key=lambda d: d['score'], reverse=True)
    dupes = dupes[:10]
    logger.info('rag.rerank.completed', extra={'extra': {'candidates': len(cand_texts), 'returned': len(dupes), 'latency_ms': int((time.time()-start_all)*1000)}})
    return dupes

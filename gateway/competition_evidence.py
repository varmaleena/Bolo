"""Measured, tenant-scoped evidence. No fabricated ROI, field accuracy or billing estimates."""
import hashlib
import math
from datetime import datetime
from fastapi import APIRouter, HTTPException
from agents.firestore_schema import get_store
from gateway.identity import current_identity, scoped_rows

router = APIRouter()


def record_voice_sample(tenant, uid, session, language, milliseconds):
    if not uid or not tenant or not 150 <= milliseconds <= 120000:
        return
    store = get_store()
    identifier = hashlib.sha256((tenant + ':' + session).encode()).hexdigest()
    row = store.get_doc('voice_measurements', identifier) or {}
    samples = [*row.get('samples_ms', []), milliseconds][-200:]
    store.set_doc('voice_measurements', identifier, {
        'id': identifier, 'tenant_id': tenant, 'created_by': uid, 'language': language,
        'samples_ms': samples, 'turn_count': row.get('turn_count', 0) + 1,
        'method': 'server_energy_vad_to_first_model_audio',
    })


def _modality_tokens(details, modality):
    return sum(int(getattr(d, 'token_count', 0) or 0) for d in details or [] if str(getattr(d, 'modality', '')).upper().endswith(modality))


def record_model_usage(purpose, model, usage, tenant=None):
    """Add one model response's billed token counts (from Gemini's own usage_metadata) to the tenant's totals."""
    if usage is None:
        return
    if not tenant:
        identity = None
        try:
            from gateway.identity import current_identity
            identity = current_identity.get()
        except Exception:
            pass
        tenant = (identity or {}).get('tenant_id')
    if not tenant:
        return
    prompt = int(getattr(usage, 'prompt_token_count', 0) or 0)
    output = int(getattr(usage, 'response_token_count', None) or getattr(usage, 'candidates_token_count', None) or 0) + int(getattr(usage, 'thoughts_token_count', 0) or 0)
    if not prompt and not output:
        return
    output_details = getattr(usage, 'response_tokens_details', None) or getattr(usage, 'candidates_tokens_details', None)
    counts = {'input_tokens': prompt, 'output_tokens': output,
              'input_audio_tokens': _modality_tokens(getattr(usage, 'prompt_tokens_details', None), 'AUDIO'),
              'output_audio_tokens': _modality_tokens(output_details, 'AUDIO'), 'responses': 1}
    store = get_store()
    identifier = hashlib.sha256(f'{tenant}:{purpose}:{model}'.encode()).hexdigest()
    row = store.get_doc('model_usage', identifier) or {'id': identifier, 'tenant_id': tenant, 'purpose': purpose, 'model': model}
    for key, value in counts.items():
        row[key] = int(row.get(key, 0)) + value
    store.set_doc('model_usage', identifier, row)


def usage_cost(rows):
    """USD cost from configured per-million-token rates (config/models.yaml pricing). None when a model has no rates."""
    from agents.model_config import load_models_config
    pricing = (load_models_config() or {}).get('pricing_usd_per_million_tokens') or {}
    total = 0.0
    for row in rows:
        rates = pricing.get(row['model'])
        if not rates:
            return None
        audio_in, audio_out = row.get('input_audio_tokens', 0), row.get('output_audio_tokens', 0)
        total += ((row['input_tokens'] - audio_in) * rates['input'] + audio_in * rates.get('input_audio', rates['input'])
                  + (row['output_tokens'] - audio_out) * rates['output'] + audio_out * rates.get('output_audio', rates['output'])) / 1e6
    return total


def percentile(values, fraction):
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)] if values else None


@router.get('/api/competition-evidence')
def evidence():
    identity = current_identity.get()
    if not identity or identity['access_role'] not in {'manager','owner','admin'}:
        raise HTTPException(403, 'Manager access is required')
    store = get_store()
    tenant = identity['tenant_id']
    tasks = scoped_rows(store.query_docs('tasks', {'tenant_id': tenant}))
    completed = [row for row in tasks if row.get('status') == 'done']
    durations = []
    for row in completed:
        try:
            seconds = (datetime.fromisoformat(row['completed_at'].replace('Z','+00:00')) - datetime.fromisoformat(row['created_at'].replace('Z','+00:00'))).total_seconds()
            if seconds >= 0: durations.append(round(seconds, 2))
        except (KeyError, TypeError, ValueError): pass
    measurements = scoped_rows(store.query_docs('voice_measurements', {'tenant_id': tenant}))
    samples = [sample for row in measurements for sample in row.get('samples_ms', [])]
    posted = sum(row.get('erp_post', {}).get('status') == 'posted' for row in completed)
    from gateway.demo_measurements import measurement_summary
    return {
        'scope': 'current_demo' if identity.get('demo_sandbox') else 'authorized_team',
        'completed_transactions': len(completed), 'verified_erp_posts': posted,
        'human_approvals': sum(row.get('status') == 'approved' for row in scoped_rows(store.query_docs('approvals', {'tenant_id': tenant}))),
        'workflow_wall_seconds': {'sample_count':len(durations), 'p50':percentile(durations,.5), 'p95':percentile(durations,.95)},
        'voice_response_ms': {'sample_count':len(samples), 'p50':percentile(samples,.5), 'p95':percentile(samples,.95), 'method':'server energy VAD to first model audio; excludes browser playback and network delivery; up to 200 recent turns per session'},
        'observed_voice_languages': sorted({row['language'] for row in measurements}),
        'model_usage': usage_summary(store, tenant, len(completed)),
        'roi': {'status':'unmeasured', 'reason':'Requires observed manual and assisted labor times and actual attributed costs; workflow wall time is not labor saved.'},
        'field_resilience': 'Requires human-recorded speech and representative warehouse noise acceptance.',
        'proof': measurement_summary(tasks,tenant),
    }


def usage_summary(store, tenant, completed):
    rows = store.query_docs('model_usage', {'tenant_id': tenant})
    totals = {key: sum(int(r.get(key, 0)) for r in rows) for key in ('input_tokens', 'output_tokens', 'responses')}
    by_purpose = {}
    for row in rows:
        entry = by_purpose.setdefault(row['purpose'], {'input_tokens': 0, 'output_tokens': 0, 'responses': 0})
        for key in entry: entry[key] += int(row.get(key, 0))
    cost = usage_cost(rows) if rows else None
    per = lambda value: round(value / completed, 1) if completed and value is not None else None
    return {'method': "Gemini usage_metadata summed per response for voice, document reading and computer use in this workspace; includes conversation that did not end in a transaction.",
            **totals, 'by_purpose': by_purpose,
            'tokens_per_transaction': per(totals['input_tokens'] + totals['output_tokens']) if rows else None,
            'cost_usd': round(cost, 4) if cost is not None else None,
            'cost_usd_per_transaction': round(cost / completed, 4) if cost is not None and completed else None,
            'pricing': 'configured' if cost is not None else 'not configured: add model rates to config/models.yaml pricing_usd_per_million_tokens'}

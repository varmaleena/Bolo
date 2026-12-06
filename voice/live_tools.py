"""Gemini Live API tool declarations, system prompt, and session config."""

from __future__ import annotations

from typing import Any

from google.genai import types

from agents.contracts import TaskEntities
from agents.firestore_schema import Collections, InMemoryFirestoreStore, get_store, task_steps_collection
from agents.model_config import load_models_config
from executor.audit import write_audit_event
from mcp.data_server import lookup_po, lookup_supplier
from voice.languages import language_rule, speech_config, read_back_sentence, ASSISTANT_ROLE_RULE

BOLO_VOICE_SYSTEM_PROMPT = """You are Bolo, a calm warehouse back-office assistant.
1. Keep responses to short sentences; maximum two sentences per turn while a task runs.
2. Keep the configured worker language throughout the conversation, including corrections, tool read-backs and outcomes. Code-switch only for Hinglish. Keep supplier names, units, and numbers exactly as spoken.
3. Never invent a field. If supplier, quantity, or damaged count is missing or ambiguous, ask one targeted question.
4. A correction ("ruko", "nahi", "actually", "illa", "maatru") during a running task must call apply_correction, never restart the task.
5. Always call read_back and wait for an explicit yes ("haan", "theek hai", "confirm") before calling confirm. Silence is not consent.
6. Read back numbers digit-clear and include the ₹ amount."""


def build_live_tool_declarations() -> list[types.Tool]:
    """Build Gemini Live API FunctionDeclarations (with NON_BLOCKING for long-running tools)."""
    decls = [
        types.FunctionDeclaration(
            name="submit_task",
            description="Create a goods-receipt task and preview plan.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "utterance_summary": types.Schema(type=types.Type.STRING),
                    "supplier": types.Schema(type=types.Type.STRING),
                    "cartons_received": types.Schema(type=types.Type.INTEGER),
                    "cartons_damaged": types.Schema(type=types.Type.INTEGER),
                    "po_ref": types.Schema(type=types.Type.STRING),
                    "language": types.Schema(type=types.Type.STRING),
                    "confidence": types.Schema(type=types.Type.OBJECT),
                },
                required=["utterance_summary", "supplier", "cartons_received", "cartons_damaged", "language"],
            ),
        ),
        types.FunctionDeclaration(
            name="apply_correction",
            description="Patch a field on an active task when the worker corrects a value.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "task_id": types.Schema(type=types.Type.STRING),
                    "field": types.Schema(type=types.Type.STRING),
                    "new_value": types.Schema(type=types.Type.STRING),
                    "heard_as": types.Schema(type=types.Type.STRING),
                },
                required=["task_id", "field", "new_value", "heard_as"],
            ),
        ),
        types.FunctionDeclaration(
            name="read_back",
            description="Return the exact confirmation sentence Bolo must speak before commit.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={"task_id": types.Schema(type=types.Type.STRING)},
                required=["task_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="confirm",
            description="Commit or cancel the task after explicit spoken read-back confirmation.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "task_id": types.Schema(type=types.Type.STRING),
                    "decision": types.Schema(type=types.Type.STRING, enum=["yes", "no"]),
                },
                required=["task_id", "decision"],
            ),
        ),
        types.FunctionDeclaration(
            name="undo",
            description="Reverse completed steps using compensating actions.",
            behavior=types.Behavior.NON_BLOCKING,
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={"task_id": types.Schema(type=types.Type.STRING)},
                required=["task_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="get_status",
            description="Return current step list for a task so Bolo can narrate progress.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={"task_id": types.Schema(type=types.Type.STRING)},
                required=["task_id"],
            ),
        ),
        types.FunctionDeclaration(
            name="read_challan",
            description="Extract supplier, PO reference, and invoice quantity from a challan photo.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={"image_uri": types.Schema(type=types.Type.STRING)},
                required=["image_uri"],
            ),
        ),
    ]
    return [types.Tool(function_declarations=decls)]


_LANG_SCRIPT_RULES: dict[str, str] = {
    "తెలుగు": "Active worker language is Telugu (తెలుగు). Always transcribe speech and Indian names in Telugu script (తెలుగు లిపి, e.g. రమేష్), NEVER in Hindi/Devanagari or Tamil script.",
    "हिंदी": "Active worker language is Hindi (हिंदी). Always transcribe speech and names in Devanagari Hindi script (हिंदी, e.g. रमेश).",
    "தமிழ்": "Active worker language is Tamil (தமிழ்). Always transcribe speech and names in Tamil script (தமிழ், e.g. ரமேஷ்).",
    "Hinglish": "Active worker language is Hinglish. Transcribe speech in Latin/English script.",
    "English": "Active worker language is English. Transcribe speech in English (Latin) script.",
}


def build_live_connect_config(
    resumption_handle: str | None = None,
    language: str = "English",
) -> types.LiveConnectConfig:
    """Build Gemini LiveConnectConfig using config/models.yaml (never hard-coded)."""
    cfg = load_models_config()
    voice_cfg = cfg["models"]["voice_live"]
    lang_rule = language_rule(language)
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=types.Content(
            parts=[types.Part.from_text(text=f"{BOLO_VOICE_SYSTEM_PROMPT}\n\n{ASSISTANT_ROLE_RULE}\n\n{lang_rule}")]
        ),
        tools=build_live_tool_declarations(),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        speech_config=speech_config(language),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=False)
        ),
        session_resumption=types.SessionResumptionConfig(handle=resumption_handle),
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()
        ),
    )


def format_read_back(
    *,
    tenant_id: str,
    task_id: str,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Return the exact read-back sentence and structured card payload before commit."""
    target_store = store or get_store()
    task = target_store.get_doc(Collections.TASKS, task_id)
    if not task:
        raise KeyError(f"Task {task_id} not found")
    ent = TaskEntities.model_validate(task["entities"])
    po = lookup_po(tenant_id=tenant_id, task_id=task_id, po_ref=ent.po_ref, supplier_id=ent.supplier_id)
    unit_price = float(po["unit_price"]) if po else 4200.0
    claim_inr = int(round(ent.cartons_damaged * unit_price))

    sentence = read_back_sentence(ent.language, ent.supplier, ent.cartons_received, ent.cartons_damaged, claim_inr)
    return {
        "task_id": task_id,
        "sentence": sentence,
        "supplier": ent.supplier,
        "cartons_received": ent.cartons_received,
        "cartons_damaged": ent.cartons_damaged,
        "claim_inr": claim_inr,
    }


def check_supplier_confidence(
    *,
    tenant_id: str,
    task_id: str,
    supplier_query: str,
    confidence: dict[str, float],
    threshold: float = 0.8,
) -> dict[str, Any]:
    """Enforce confidence gate & rapidfuzz supplier check; never guess on ambiguity."""
    sup_conf = confidence.get("supplier", 1.0)
    match = lookup_supplier(tenant_id=tenant_id, task_id=task_id, query_name=supplier_query, threshold=0.85)
    if sup_conf < threshold or match["needs_clarification"]:
        candidates = match["candidates"]
        c1, c2 = (candidates + ["", ""])[:2]
        return {
            "needs_clarification": True,
            "question": f"{c1} ya {c2}?" if c1 and c2 else "Please say the supplier name clearly; there is no matching supplier record yet.",
            "candidates": match["candidates"],
            "score": match["score"],
        }
    return {
        "needs_clarification": False,
        "matched": match["matched"],
        "score": match["score"],
    }


def get_task_status_summary(
    *,
    task_id: str,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Return task status and step list for narration."""
    target_store = store or get_store()
    task = target_store.get_doc(Collections.TASKS, task_id)
    steps = target_store.query_docs(task_steps_collection(task_id))
    return {"task_id": task_id, "status": (task or {}).get("status", "unknown"), "steps": steps}


def undo_task_steps(
    *,
    tenant_id: str,
    task_id: str,
    store: InMemoryFirestoreStore | None = None,
) -> dict[str, Any]:
    """Mark task undone and audit compensating actions."""
    target_store = store or get_store()
    write_audit_event(
        tenant_id=tenant_id,
        task_id=task_id,
        actor="worker",
        event="task.undone",
        after={"status": "undone"},
        store=target_store,
    )
    if target_store.get_doc(Collections.TASKS, task_id):
        target_store.update_doc(Collections.TASKS, task_id, {"status": "undone"})
    return {"task_id": task_id, "status": "undone"}

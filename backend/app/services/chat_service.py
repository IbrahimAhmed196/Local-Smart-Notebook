"""Business logic for conversations and messages (Task 4) and the AI answer.

With `settings.rag_enabled` (default True), `ask` retrieves the top-k (default 3)
chunks from ChromaDB filtered by `user_id` and `file_id` (and `notebook_id`),
generates a grounded answer from those chunks (or returns
"I couldn't find this in your documents." when no related chunks exist), and
saves the answer together with the exact source passages (`citations`).
"""
import asyncio
import logging
import math
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.database.models import Conversation, Document, Infographic, Message, Notebook, User
from app.llm.ollama_client import LlmChatError, OllamaChatClient
from app.services import document_context

log = logging.getLogger(__name__)

USER_SENDER = "user"
ASSISTANT_SENDER = "assistant"

SYSTEM_PROMPT = """You are the assistant of a personal notebook app. Answer the user's question helpfully and accurately.
- Reply in the same language as the user's last message.
- When DOCUMENT EXCERPTS are given, answer from them and say which file the information comes from, for example (report.pdf, page 3).
- If the excerpts do not contain the answer, say so plainly, then you may add what you know and mark it clearly as general knowledge.
- Never invent facts, numbers or quotes that are not in the excerpts.
- Use the earlier messages of the conversation to understand follow-up questions."""

NO_DOCUMENTS_NOTE = "The notebook has no readable uploaded documents, so answer from general knowledge."

STRICT_RAG_SYSTEM_PROMPT = """You are a precise research assistant. Answer the user's question STRICTLY using ONLY the provided document excerpts below.
Rules:
- Do NOT use external knowledge or make assumptions beyond what is explicitly stated in the provided excerpts.
- Synthesize information across the provided excerpts when multiple sources are relevant, and cite them using [1], [2], etc.
- If the answer cannot be found in the provided excerpts, reply clearly: "I couldn't find information about this in the selected document(s)." """

STRICT_NO_EVIDENCE_REPLY = "I couldn't find information about this in the selected document(s)."

PURE_CHAT_SYSTEM_PROMPT = """You are a helpful, intelligent AI assistant inside Local Smart Notebook.
Engage in a natural, helpful conversation with the user using the ongoing chat history and your general knowledge."""

RAG_TOP_K_CHUNKS = 10
PURE_CHAT_REPLY_RESERVE_TOKENS = 1024   # headroom inside num_ctx for the assistant's reply
MIN_PARTIAL_MESSAGE_TOKENS = 64         # minimum remaining room to pack a partial boundary message
CHATML_FRAMING_TOKENS = 6               # <|im_start|>role\n ... <|im_end|>\n overhead per message


def create_conversation(
    db: Session, user: User, notebook_id: int, title: str
) -> Conversation | None:
    """None if the notebook does not exist or is not the user's (the router answers 404)."""
    notebook = db.get(Notebook, notebook_id)
    if notebook is None or notebook.user_id != user.id:
        return None
    conversation = Conversation(title=title, notebook_id=notebook_id)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def list_conversations(
    db: Session, user: User, notebook_id: int | None, limit: int, offset: int
) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .join(Notebook, Notebook.id == Conversation.notebook_id)
        .where(Notebook.user_id == user.id)
    )
    if notebook_id is not None:
        stmt = stmt.where(Conversation.notebook_id == notebook_id)
    stmt = (
        stmt.order_by(Conversation.created_at.desc(), Conversation.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def get_history(
    db: Session, conversation: Conversation, limit: int, offset: int
) -> list[Message]:
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.timestamp.asc(), Message.id.asc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_messages(db: Session, conversation: Conversation) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation.id)
        )
        or 0
    )


def update_conversation(db: Session, conversation: Conversation, title: str) -> Conversation:
    conversation.title = title
    db.commit()
    db.refresh(conversation)
    return conversation


def delete_conversation(db: Session, conversation: Conversation) -> None:
    from app.services import file_storage

    user_id = conversation.notebook.user_id
    conv_id = conversation.id
    chat_docs = list(db.scalars(select(Document).where(Document.conversation_id == conv_id)))
    for d in chat_docs:
        file_storage.delete(d.file_path)
        (settings.temp_dir / "db_spreadsheets" / f"doc_{d.id}.{d.file_type}").unlink(missing_ok=True)
    if settings.rag_enabled:
        from app.services import rag_service

        try:
            rag_service.remove_conversation(user_id, conv_id)
        except Exception:
            log.exception("Could not remove vectors of conversation %s", conv_id)
    db.delete(conversation)  # its messages and chat-owned documents go with it (cascade)
    db.commit()


def add_message(
    db: Session,
    conversation: Conversation,
    content: str,
    sender: str = USER_SENDER,
    feature: str = "chat",
    artifact_path: str | None = None,
    artifact_type: str | None = None,
    citations: list[dict] | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        sender=sender,
        content=content,
        feature=feature,
        artifact_path=artifact_path,
        artifact_type=artifact_type,
        citations=citations,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


# ---- AI answer -------------------------------------------------------------------------

@dataclass
class Exchange:
    user_message: Message
    assistant_message: Message | None = None
    error: str | None = None
    sources: list[str] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    found: bool = True
    best_score: float = 0.0


def get_chat_client() -> OllamaChatClient:
    """One place that builds the client (tests replace this with a fake)."""
    return OllamaChatClient(
        model_name=settings.chat_model,
        base_url=settings.ollama_base_url,
        timeout=settings.chat_timeout_seconds,
    )


def _estimate_message_tokens(content: str) -> int:
    """Conservative token estimate across Latin & Arabic/UTF-8 text plus ChatML framing."""
    utf8_bytes = len((content or "").encode("utf-8"))
    return math.ceil(utf8_bytes / 3.5) + CHATML_FRAMING_TOKENS


def _truncate_to_token_budget(content: str, token_budget: int) -> str:
    """Truncate an oversized single message (keeping its newest tail) to fit `token_budget`."""
    usable_tokens = max(token_budget - CHATML_FRAMING_TOKENS - 4, 32)
    max_bytes = int(usable_tokens * 3.5)
    raw = (content or "").encode("utf-8")
    if len(raw) <= max_bytes:
        return content or ""
    tail = raw[-max_bytes:].decode("utf-8", errors="ignore").lstrip()
    return f"…{tail}"


def _history_fitting_context(
    db: Session,
    conversation: Conversation,
    before_id: int,
    token_budget: int,
) -> list[dict]:
    """Select history by message date (`Message.timestamp` newest-first) until `token_budget` is full.

    1. Queries all messages of `conversation.id` (excluding `before_id`) ordered strictly by
       `Message.timestamp.desc(), Message.id.desc()` (newest date first).
    2. Packs newest messages first until `token_budget` is full (truncating the boundary message
       if room remains so the context window is utilized completely).
    3. Reverses the selected newest slice into chronological order (`oldest kept -> newest`) so
       conversational turns read naturally right before the current user question.
    """
    if token_budget <= 0:
        return []

    rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id, Message.id != before_id)
            .order_by(Message.timestamp.desc(), Message.id.desc())
        )
    )

    kept: list[dict] = []
    used_tokens = 0
    for msg in rows:
        role = "user" if msg.sender == USER_SENDER else "assistant"
        cost = _estimate_message_tokens(msg.content)
        if used_tokens + cost <= token_budget:
            kept.append({"role": role, "content": msg.content})
            used_tokens += cost
            continue

        remaining = token_budget - used_tokens
        if not kept or remaining >= MIN_PARTIAL_MESSAGE_TOKENS:
            kept.append(
                {
                    "role": role,
                    "content": _truncate_to_token_budget(msg.content, max(remaining, 48)),
                }
            )
        break

    kept.reverse()
    return kept


def _recent_history(
    db: Session,
    conversation: Conversation,
    before_id: int,
    limit: int | None = None,
) -> list[dict]:
    """The newest messages of the chat by `Message.timestamp` before the new question."""
    max_msgs = limit if limit is not None else settings.chat_history_messages
    rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id, Message.id != before_id)
            .order_by(Message.timestamp.desc(), Message.id.desc())
            .limit(max_msgs)
        )
    )
    rows.reverse()
    return [
        {
            "role": "user" if m.sender == USER_SENDER else "assistant",
            "content": m.content,
        }
        for m in rows
    ]


def build_prompt(
    db: Session, conversation: Conversation, question: str, before_id: int
) -> tuple[list[dict], list[str]]:
    """The messages sent to the model, and the names of the files that were used."""
    context, sources = document_context.build_context(
        db, conversation.notebook_id, question, settings.chat_context_chars
    )
    system = SYSTEM_PROMPT + "\n\n" + (
        f"DOCUMENT EXCERPTS:\n{context}" if context else NO_DOCUMENTS_NOTE
    )
    messages = [{"role": "system", "content": system}]
    messages.extend(_recent_history(db, conversation, before_id))
    messages.append({"role": "user", "content": question})
    return messages, sources


def _answer_with_rag(
    db: Session,
    conversation: Conversation,
    question: str,
    target_doc_ids: list[int],
    before_msg_id: int,
) -> tuple[str, list[str], list[dict], bool, float]:
    """Branch A: Strict Multi-File RAG filtered exclusively to `target_doc_ids`."""
    from app.services import rag_service

    user_id = conversation.notebook.user_id
    notebook_id = conversation.notebook_id
    conv_id = conversation.id

    rag_service.ensure_indexed(
        db,
        user_id,
        notebook_id,
        conversation_id=conv_id,
        document_ids=target_doc_ids,
    )
    result = rag_service.retrieve(
        question,
        user_id=user_id,
        notebook_id=notebook_id,
        conversation_id=conv_id,
        document_ids=target_doc_ids,
        top_k=RAG_TOP_K_CHUNKS,
    )
    if not result.has_evidence:
        return STRICT_NO_EVIDENCE_REPLY, [], [], False, result.best_score

    num_ctx = settings.chat_num_ctx
    excerpts = rag_service._rag()["retrieval"].format_context(result)
    user_turn_content = (
        f"Document Excerpts:\n{excerpts}\n\n"
        f"Question: {question}\n\n"
        "Answer strictly from the excerpts above, citing sources as [1], [2], etc."
    )
    sys_content = STRICT_RAG_SYSTEM_PROMPT.strip()
    rag_fixed_tokens = (
        _estimate_message_tokens(sys_content)
        + _estimate_message_tokens(user_turn_content)
        + PURE_CHAT_REPLY_RESERVE_TOKENS
    )
    rag_history_budget = max(num_ctx - rag_fixed_tokens, 0)

    prompt: list[dict] = [{"role": "system", "content": sys_content}]
    prompt.extend(_history_fitting_context(db, conversation, before_msg_id, rag_history_budget))
    prompt.append({"role": "user", "content": user_turn_content})

    raw = get_chat_client().chat(
        prompt,
        temperature=settings.rag_temperature,
        num_ctx=num_ctx,
    )
    answer = (raw or "").strip() or STRICT_NO_EVIDENCE_REPLY
    found = answer != STRICT_NO_EVIDENCE_REPLY
    cites = rag_service.citations(result) if found else []
    sources = list(dict.fromkeys(c["filename"] for c in cites))
    return answer, sources, cites, found, result.best_score


def _answer_pure_chat(
    db: Session,
    conversation: Conversation,
    question: str,
    before_msg_id: int,
) -> str:
    """Branch B: Pure Conversational Chat (bypasses ChromaDB completely).

    Sends EVERY message in this chat that fits inside `settings.chat_num_ctx`
    (reserving headroom for the system prompt, the new user question, and the reply).
    """
    num_ctx = settings.chat_num_ctx
    fixed_tokens = (
        _estimate_message_tokens(PURE_CHAT_SYSTEM_PROMPT)
        + _estimate_message_tokens(question)
        + PURE_CHAT_REPLY_RESERVE_TOKENS
    )
    history_budget = max(num_ctx - fixed_tokens, 256)

    prompt: list[dict] = [{"role": "system", "content": PURE_CHAT_SYSTEM_PROMPT}]
    prompt.extend(_history_fitting_context(db, conversation, before_msg_id, history_budget))
    prompt.append({"role": "user", "content": question})
    return get_chat_client().chat(
        prompt,
        temperature=settings.chat_temperature,
        num_ctx=num_ctx,
    )


def ask(
    db: Session,
    conversation: Conversation,
    content: str,
    feature: str = "chat",
    document_id: int | None = None,
    document_ids: list[int | str] | None = None,
) -> Exchange:
    """Store the question, get the model's answer, store that too.

    The question is saved even if the model is down: the caller then gets `error` and no
    assistant message, and the user can simply ask again.
    """
    raw_targets: list[int | str] = []
    if document_ids:
        raw_targets = [d for d in document_ids if d is not None and str(d) != "all"]
    elif document_id is not None and str(document_id) != "all":
        raw_targets = [document_id]

    target_ids: list[int] = []
    for raw_id in raw_targets:
        if not str(raw_id).isdigit():
            raise NotFoundError("Document not found in this chat.")
        did = int(raw_id)
        doc = db.get(Document, did)
        if (
            doc is None
            or doc.notebook_id != conversation.notebook_id
            or doc.conversation_id != conversation.id
        ):
            raise NotFoundError("Document not found in this chat.")
        if did not in target_ids:
            target_ids.append(did)

    user_message = add_message(db, conversation, content, USER_SENDER, feature=feature or "chat")

    if feature == "infographic":
        try:
            from app.infographic.pipeline import generate_infographic_plan
            from app.infographic.rendering import render_infographic
            from app.artifacts import manager

            report_text = content
            sources: list[str] = []
            source_doc: Document | None = None

            if target_ids:
                source_doc = db.get(Document, target_ids[0])
                if source_doc is not None:
                    doc_chunks = [
                        document_context.Chunk(source_doc.filename, page, piece)
                        for page, page_text in document_context.read_document(source_doc)
                        for piece in document_context._split(page_text)
                    ]
                    picked = document_context.pick_chunks(
                        doc_chunks, content, settings.chat_context_chars
                    )
                    doc_text = document_context.format_context(picked)
                    if doc_text:
                        report_text = f"Instructions: {content}\n\n{doc_text}"
                        sources = [source_doc.filename]
            else:
                # Only read documents belonging to THIS chat (never share across chats)
                chat_docs = list(
                    db.scalars(
                        select(Document)
                        .where(Document.conversation_id == conversation.id)
                        .order_by(Document.uploaded_at.asc(), Document.id.asc())
                    )
                )
                if chat_docs:
                    doc_chunks = [
                        document_context.Chunk(d.filename, page, piece)
                        for d in chat_docs
                        for page, page_text in document_context.read_document(d)
                        for piece in document_context._split(page_text)
                    ]
                    picked = document_context.pick_chunks(
                        doc_chunks, content, settings.chat_context_chars
                    )
                    doc_text = document_context.format_context(picked)
                    if doc_text:
                        report_text = f"Instructions: {content}\n\n{doc_text}"
                        sources = list(dict.fromkeys(c.filename for c in picked))

            plan = generate_infographic_plan(report_text)
            try:
                from app.infographic.image_generation import (
                    generate_illustration,
                    generate_step_icons,
                )
            except Exception as image_import_exc:
                log.warning(
                    "Local image generation is unavailable; using built-in theme visuals: %s",
                    image_import_exc,
                )
            else:
                try:
                    plan.illustration_data_url = generate_illustration(
                        plan.title, plan.subtitle, plan.summary, theme=plan.theme
                    )
                except Exception as image_exc:
                    log.warning("Hero artwork unavailable; using local theme visual: %s", image_exc)
                try:
                    generate_step_icons(plan, theme=plan.theme)
                except Exception as image_exc:
                    log.warning("Step artwork unavailable; using local theme visuals: %s", image_exc)

            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as pool:
                        rendered = pool.submit(asyncio.run, render_infographic(plan, output_format="png", scale=2.0)).result()
                else:
                    rendered = loop.run_until_complete(render_infographic(plan, output_format="png", scale=2.0))
            except RuntimeError:
                rendered = asyncio.run(render_infographic(plan, output_format="png", scale=2.0))

            filename = f"infographic_{user_message.id}.png"
            rel_path = f"notebook_{conversation.notebook_id}/infographics/{filename}"
            abs_path = manager.resolve(rel_path)
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            abs_path.write_bytes(rendered.content)

            infographic_row = Infographic(
                notebook_id=conversation.notebook_id,
                conversation_id=conversation.id,
                document_id=source_doc.id if source_doc else None,
                source_filename=source_doc.filename if source_doc else (sources[0] if sources else None),
                title=(getattr(plan, "title", None) or content[:120]).strip(),
                prompt=content,
                plan=plan.model_dump(mode="json") if hasattr(plan, "model_dump") else {},
                image_data=rendered.content,
                mime_type=getattr(rendered, "media_type", "image/png") or "image/png",
                file_path=rel_path,
            )
            db.add(infographic_row)
            db.commit()
            db.refresh(infographic_row)

            caption = (
                f'Infographic "{infographic_row.title}" generated from "{infographic_row.source_filename}":'
                if infographic_row.source_filename
                else f'Here is your generated infographic ("{infographic_row.title}"):'
            )
            assistant_message = add_message(
                db,
                conversation,
                caption,
                ASSISTANT_SENDER,
                feature="infographic",
                artifact_path=rel_path,
                artifact_type="image/png",
            )
            return Exchange(user_message, assistant_message, sources=sources)
        except Exception as exc:
            log.warning("Infographic generation failed: %s", exc)
            return Exchange(user_message, error=f"Infographic generation failed: {exc}")

    try:
        if settings.rag_enabled:
            if len(target_ids) > 0:
                # Branch A: 1+ files selected -> Strict Selected-Files RAG
                answer, sources, cites, found, best_score = _answer_with_rag(
                    db, conversation, content, target_ids, user_message.id
                )
            else:
                # Branch B: 0 files selected -> Pure Conversational Chat (no ChromaDB)
                answer = _answer_pure_chat(db, conversation, content, user_message.id)
                sources, cites, found, best_score = [], [], True, 0.0
        else:
            prompt, sources = build_prompt(db, conversation, content, user_message.id)
            answer = get_chat_client().chat(
                prompt,
                temperature=settings.chat_temperature,
                num_ctx=settings.chat_num_ctx,
            )
            cites, found, best_score = [], True, 0.0
    except LlmChatError as exc:
        log.warning("Chat answer failed: %s", exc)
        return Exchange(user_message, error=str(exc))
    except Exception:
        log.exception("Unexpected error while answering a chat message")
        return Exchange(user_message, error="Something went wrong while preparing the answer.")

    assistant_message = add_message(
        db,
        conversation,
        answer,
        ASSISTANT_SENDER,
        feature=feature or "chat",
        citations=cites or None,
    )
    return Exchange(
        user_message,
        assistant_message,
        sources=sources,
        citations=cites,
        found=found,
        best_score=best_score,
    )

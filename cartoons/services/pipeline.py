"""
One chat turn: user message in -> Gemini call(s) -> assistant message with image(s) out.
Used by the web view, the Regenerate button, and the benchmark command.
"""
from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from ..models import ChatSession, Generation, Message, StyleLane
from . import gemini, guardrails, prompts
from .images import ext_for, to_input_image

log = logging.getLogger("cartoons.pipeline")
cost_log = logging.getLogger("cartoons.costs")


@dataclass
class TurnRequest:
    prompt: str
    style: StyleLane | None = None
    model_name: str = ""
    size_key: str = ""
    variants: int = 1
    reference_upload: object = None          # UploadedFile
    reference_generation: Generation | None = None
    parent_generation: Generation | None = None
    source: str = "chat"
    display_text: str | None = None          # what the user bubble shows (defaults to prompt)


def _resolve(req: TurnRequest):
    model = req.model_name if req.model_name in settings.GEMINI_MODELS else settings.DEFAULT_MODEL
    size_key = req.size_key if req.size_key in settings.IMAGE_SIZES else settings.DEFAULT_SIZE
    variants = 4 if req.variants == 4 else 1
    return model, size_key, variants


def run_turn(session: ChatSession, req: TurnRequest) -> tuple[Message, Message]:
    model, size_key, variants = _resolve(req)
    parent = req.parent_generation
    aspect = parent.aspect_ratio if parent else settings.IMAGE_SIZES[size_key]["aspect_ratio"]
    style = None if parent else req.style  # edits keep the parent's look; style refs would fight it

    user_msg = Message.objects.create(
        session=session,
        role=Message.USER,
        text=req.display_text if req.display_text is not None else req.prompt,
        style=style,
        model_name=model,
        size_key=size_key,
        variants=variants,
        reference_generation=req.reference_generation,
        parent_generation=parent,
    )
    if req.reference_upload:
        user_msg.reference_upload.save(req.reference_upload.name, req.reference_upload, save=True)

    if session.title in ("", "New chat") and req.prompt.strip():
        session.title = req.prompt.strip()[:80]
    session.save()  # bumps updated_at for the sidebar

    def fail(message: str) -> tuple[Message, Message]:
        a = Message.objects.create(session=session, role=Message.ASSISTANT, error=message, model_name=model)
        return user_msg, a

    if not req.prompt.strip():
        return fail("Type what you want drawn (or, for an edit, what to change) and send again.")

    blocked = guardrails.check_allowed(model=model, n_images=variants)
    if blocked:
        return fail(blocked)

    # --- Assemble images + prompt ------------------------------------------
    try:
        user_refs = []
        if user_msg.reference_upload:
            user_refs.append(to_input_image(user_msg.reference_upload))
        if req.reference_generation and req.reference_generation.image:
            user_refs.append(to_input_image(req.reference_generation.image))

        if parent:
            images = [to_input_image(parent.image)] + user_refs
            final_prompt = prompts.build_edit_prompt(instruction=req.prompt, n_user_refs=len(user_refs))
        else:
            style_refs = []
            if style:
                for ref in style.references.all()[: settings.MAX_STYLE_REFERENCES]:
                    try:
                        style_refs.append(to_input_image(ref.image))
                    except Exception:
                        log.warning("Skipping unreadable style reference %s", ref.pk)
            images = style_refs + user_refs
            final_prompt = prompts.build_generation_prompt(
                scene=req.prompt,
                prefix=style.prompt_prefix if style else "",
                n_style_refs=len(style_refs),
                n_user_refs=len(user_refs),
            )
    except FileNotFoundError:
        return fail("One of the images for this request is missing from disk (it may have been deleted). Try again without it.")
    except Exception:
        log.exception("Failed to prepare images")
        return fail("Couldn't read one of the reference images. Try a different image.")

    # --- Call Gemini (variants run in parallel) ------------------------------
    def call(_i):
        try:
            return gemini.generate_image(model=model, prompt=final_prompt, images=images, aspect_ratio=aspect)
        except gemini.GeminiError as exc:
            return exc
        except Exception as exc:  # never let a bug crash the page
            log.exception("Unexpected generation failure")
            return gemini.GeminiError(f"Something unexpected went wrong ({type(exc).__name__}). Try again.")

    if variants == 1:
        results = [call(0)]
    else:
        with ThreadPoolExecutor(max_workers=variants) as pool:
            results = list(pool.map(call, range(variants)))

    # --- Save -------------------------------------------------------------
    assistant = Message.objects.create(session=session, role=Message.ASSISTANT, model_name=model)
    price = guardrails.price_for(model)
    saved, errors = [], []
    for i, res in enumerate(results):
        if isinstance(res, gemini.GeminiError):
            errors.append(res.user_message)
            continue
        gen = Generation(
            session=session,
            request_message=user_msg,
            message=assistant,
            parent=parent,
            user_prompt=req.prompt,
            final_prompt=final_prompt,
            style=style,
            style_name=style.name if style else "",
            model_name=model,
            aspect_ratio=aspect,
            estimated_cost=price,
            variant_index=i,
            source=req.source,
            created_at=timezone.now(),
        )
        gen.image.save(f"{uuid.uuid4().hex}{ext_for(res.mime_type)}", ContentFile(res.data), save=True)
        saved.append(gen)
        cost_log.info(
            "generation=%s model=%s cost=$%s session=%s style=%s edit_of=%s file=%s",
            gen.pk, model, price, session.pk, gen.style_name or "-", parent.pk if parent else "-", gen.image.name,
        )

    if not saved:
        assistant.error = errors[0] if errors else "No image came back. Try again."
    else:
        bits = []
        if parent:
            bits.append(f"Edited image #{parent.pk}.")
        if errors:
            bits.append(f"{len(errors)} of {variants} variants failed: {errors[0]}")
        assistant.text = " ".join(bits)
    assistant.save()
    return user_msg, assistant


def regenerate(gen: Generation) -> tuple[Message, Message]:
    """Re-run the request that produced `gen` (same prompt, style, model, size, refs), one image."""
    src = gen.request_message
    session = gen.session or ChatSession.objects.create(title="Regenerated")
    req = TurnRequest(
        prompt=gen.user_prompt,
        style=gen.style,
        model_name=gen.model_name,
        size_key=src.size_key if src else "",
        variants=1,
        reference_generation=src.reference_generation if src else None,
        parent_generation=gen.parent,
        display_text=f"↻ Regenerate #{gen.pk}: {gen.user_prompt}",
    )
    # Carry over an uploaded reference by re-attaching the stored file.
    if src and src.reference_upload:
        from django.core.files.uploadedfile import SimpleUploadedFile

        try:
            src.reference_upload.open("rb")
            data = src.reference_upload.read()
            src.reference_upload.close()
            req.reference_upload = SimpleUploadedFile(src.reference_upload.name.rsplit("/", 1)[-1], data)
        except FileNotFoundError:
            pass
    return run_turn(session, req)

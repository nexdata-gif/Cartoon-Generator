"""
Thin wrapper around the official google-genai SDK.

Everything that can go wrong is converted into GeminiError with a plain-English
`user_message`, so the chat page can show it instead of crashing.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from django.conf import settings

log = logging.getLogger("cartoons.gemini")

BLOCK_REASONS = {
    "SAFETY": "Gemini's safety filter blocked this request.",
    "IMAGE_SAFETY": "Gemini's image safety filter blocked the picture it was drawing.",
    "PROHIBITED_CONTENT": "Gemini flagged this request as prohibited content.",
    "IMAGE_PROHIBITED_CONTENT": "Gemini flagged the image it was drawing as prohibited content.",
    "BLOCKLIST": "Your prompt contains a term on Gemini's blocklist.",
    "RECITATION": "Gemini stopped because the result looked too close to existing copyrighted material.",
    "IMAGE_RECITATION": "Gemini stopped because the image looked too close to existing copyrighted material.",
    "SPII": "Gemini blocked the request because it seemed to involve sensitive personal information.",
    "IMAGE_OTHER": "Gemini declined to draw this image without giving a specific reason.",
    "NO_IMAGE": "Gemini finished without producing an image.",
    "OTHER": "Gemini declined this request without giving a specific reason.",
}

REPHRASE_TIP = (
    " Try rephrasing: describe the satire through symbols, labels and generic figures "
    "(\"a senator\", \"a tech CEO\") rather than real people's names or graphic violence."
)


class GeminiError(Exception):
    def __init__(self, user_message: str, *, detail: str = ""):
        super().__init__(user_message)
        self.user_message = user_message
        self.detail = detail


@dataclass
class InputImage:
    data: bytes
    mime_type: str = "image/png"


@dataclass
class ImageResult:
    data: bytes
    mime_type: str
    text: str = ""
    model: str = ""
    extra: dict = field(default_factory=dict)


def _client():
    key = settings.GEMINI_API_KEY
    if not key:
        raise GeminiError(
            "No Gemini API key found. Open the .env file in the project folder, add a line "
            "GEMINI_API_KEY=your-key-here, save it, and restart the server (see README)."
        )
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(timeout=settings.GEMINI_TIMEOUT_SECONDS * 1000),
    )


def _enum_name(value) -> str:
    if value is None:
        return ""
    return str(getattr(value, "name", value)).split(".")[-1].upper()


def _translate_api_error(exc, model: str) -> GeminiError:
    from google.genai import errors

    code = getattr(exc, "code", None)
    text = str(exc)
    low = text.lower()
    if "api key not valid" in low or "api_key_invalid" in low:
        return GeminiError("Google rejected the API key. Double-check GEMINI_API_KEY in .env (no quotes or spaces) and restart the server.", detail=text)
    if code == 401:
        return GeminiError("Google didn't accept the API key (401). Copy the key again from AI Studio into .env exactly as shown — newer keys start with 'AQ.' and are fine — and make sure billing is on for its project. Restart the server after editing .env.", detail=text)
    if code == 403:
        return GeminiError("Your API key doesn't have permission for this. Make sure billing is enabled on the Google AI Studio project that owns the key — image models are paid-only.", detail=text)
    if code == 404:
        return GeminiError(f"The model '{model}' isn't available to your key — it may have been renamed or retired. Pick a different model in the dropdown, or update GEMINI_MODELS in config/settings.py.", detail=text)
    if code == 429:
        return GeminiError("Google says you've hit your rate limit or quota. Wait a minute and try again, or check your quota in Google AI Studio.", detail=text)
    if code == 400 and ("safety" in low or "blocked" in low):
        return GeminiError(BLOCK_REASONS["SAFETY"] + REPHRASE_TIP, detail=text)
    if code == 400:
        return GeminiError(f"Gemini rejected the request as invalid: {getattr(exc, 'message', '') or text[:200]}", detail=text)
    if isinstance(exc, errors.ServerError) or (code and code >= 500):
        return GeminiError("Google's servers had a problem generating this one. Hit Regenerate or try again in a moment.", detail=text)
    return GeminiError(f"Gemini returned an error ({code}). Try again in a moment.", detail=text)


def generate_image(
    *, model: str, prompt: str, images: list[InputImage] | None = None, aspect_ratio: str = "4:5"
) -> ImageResult:
    """Call Gemini once and return the first image it produces. Raises GeminiError."""
    client = _client()
    from google.genai import errors, types

    model_cfg = settings.GEMINI_MODELS.get(model, {})
    image_cfg = {"aspect_ratio": aspect_ratio}
    if model_cfg.get("image_size"):
        image_cfg["image_size"] = model_cfg["image_size"]

    contents: list = [prompt]
    for img in images or []:
        contents.append(types.Part.from_bytes(data=img.data, mime_type=img.mime_type))

    config = types.GenerateContentConfig(
        response_modalities=["TEXT", "IMAGE"],
        image_config=types.ImageConfig(**image_cfg),
    )

    try:
        response = client.models.generate_content(model=model, contents=contents, config=config)
    except errors.APIError as exc:
        log.warning("Gemini API error (%s): %s", model, exc)
        raise _translate_api_error(exc, model) from exc
    except Exception as exc:  # network, timeout, DNS…
        log.exception("Gemini call failed")
        name = type(exc).__name__
        if "timeout" in name.lower() or "timeout" in str(exc).lower():
            raise GeminiError("Gemini took too long to respond. Try again, or switch to the Fast model.") from exc
        raise GeminiError(f"Couldn't reach Gemini ({name}). Check your internet connection and try again.") from exc

    feedback = getattr(response, "prompt_feedback", None)
    block = _enum_name(getattr(feedback, "block_reason", None))
    if block and block != "BLOCK_REASON_UNSPECIFIED":
        raise GeminiError(BLOCK_REASONS.get(block, BLOCK_REASONS["OTHER"]) + REPHRASE_TIP, detail=block)

    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        raise GeminiError("Gemini returned an empty response. Try again or rephrase." + REPHRASE_TIP)

    text_bits = []
    for cand in candidates:
        content = getattr(cand, "content", None)
        for part in (getattr(content, "parts", None) or []):
            if getattr(part, "thought", False):
                continue  # Gemini 3 "thinking" drafts — not the final image
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                return ImageResult(
                    data=inline.data,
                    mime_type=inline.mime_type or "image/png",
                    text=" ".join(text_bits).strip(),
                    model=model,
                )
            if getattr(part, "text", None):
                text_bits.append(part.text)

    reason = _enum_name(getattr(candidates[0], "finish_reason", None))
    said = " ".join(text_bits).strip()
    if reason in BLOCK_REASONS and reason not in ("STOP",):
        msg = BLOCK_REASONS[reason] + REPHRASE_TIP
    else:
        msg = "Gemini answered with text instead of an image."
    if said:
        msg += f' Gemini said: "{said[:300]}"'
    raise GeminiError(msg, detail=reason)

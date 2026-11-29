"""Builds the exact text sent to Gemini. Kept separate so it's easy to tweak."""
from django.conf import settings


def build_generation_prompt(*, scene: str, prefix: str = "", n_style_refs: int = 0, n_user_refs: int = 0) -> str:
    lines = []
    if n_style_refs:
        lines.append(
            f"STYLE REFERENCES: The first {n_style_refs} attached image(s) show the target art style. "
            "Match their linework, colour palette, texture and rendering technique. "
            "Do NOT copy their subjects, characters, text or composition."
        )
    if n_user_refs:
        which = "last attached image is" if n_user_refs == 1 else f"last {n_user_refs} attached images are"
        lines.append(
            f"USER REFERENCE: The {which} supplied by the user (a character or style example). "
            "Use it as the scene description directs; if it shows a character, keep that character recognisable."
        )
    if prefix.strip():
        lines.append(f"ART STYLE: {prefix.strip()}")
    lines.append(f"SCENE: {scene.strip()}")
    lines.append(settings.GUARDRAIL_SUFFIX)
    return "\n\n".join(lines)


def build_edit_prompt(*, instruction: str, n_user_refs: int = 0) -> str:
    lines = [
        "EDIT the first attached image (a cartoon).",
        f"INSTRUCTION: {instruction.strip()}",
        "Apply ONLY that change. Keep everything else identical: composition, characters, poses, "
        "colours, art style, framing and every other piece of text.",
    ]
    if n_user_refs:
        lines.append("The other attached image(s) are references supplied by the user for this edit.")
    lines.append("All text spelled correctly. Keep it cartoonish, no photorealism.")
    return "\n\n".join(lines)

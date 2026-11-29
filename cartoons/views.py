
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST

from .models import ChatSession, Generation, Message, StyleLane
from .services import guardrails
from .services.images import UploadError, as_png_bytes, validate_upload
from .services.pipeline import TurnRequest, regenerate, run_turn


def _sidebar_sessions(current=None):
    qs = ChatSession.objects.filter(messages__isnull=False).distinct()[:60]
    sessions = list(qs)
    if current and current not in sessions:
        sessions.insert(0, current)
    return sessions


def _common_context(current=None):
    return {
        "sessions": _sidebar_sessions(current),
        "current": current,
        "cost": guardrails.cost_status(),
        "hour_used": guardrails.last_hour_count(),
        "hour_limit": settings.MAX_GENERATIONS_PER_HOUR,
        "has_key": bool(settings.GEMINI_API_KEY),
    }


def index(request):
    latest = ChatSession.objects.filter(messages__isnull=False).distinct().first()
    return redirect("chat", session_id=latest.pk) if latest else redirect("new_chat")


def new_chat(request):
    empty = ChatSession.objects.filter(messages__isnull=True).first()
    session = empty or ChatSession.objects.create()
    return redirect("chat", session_id=session.pk)


def chat(request, session_id):
    session = get_object_or_404(ChatSession, pk=session_id)
    messages = (
        session.messages.select_related("style", "parent_generation", "reference_generation")
        .prefetch_related("generations")
        .all()
    )
    ctx = _common_context(session)
    ctx.update(
        {
            "messages": messages,
            "lanes": StyleLane.objects.filter(is_active=True).prefetch_related("references"),
            "models": settings.GEMINI_MODELS,
            "default_model": settings.DEFAULT_MODEL,
            "sizes": settings.IMAGE_SIZES,
            "default_size": settings.DEFAULT_SIZE,
        }
    )
    return render(request, "cartoons/chat.html", ctx)


def _turn_response(request, session, user_msg, assistant_msg):
    if request.headers.get("HX-Request"):
        html = render_to_string(
            "cartoons/partials/_turn.html",
            {"turn": [user_msg, assistant_msg], **_common_context(session)},
            request=request,
        )
        return HttpResponse(html)
    gens = list(assistant_msg.generations.all())
    return JsonResponse(
        {
            "ok": not assistant_msg.error,
            "error": assistant_msg.error or None,
            "session_id": session.pk,
            "images": [
                {"id": g.pk, "url": g.image.url, "model": g.model_name, "estimated_cost": float(g.estimated_cost)}
                for g in gens
            ],
            "month_total_usd": float(guardrails.month_total()),
        }
    )


def _get_gen(value):
    if not value:
        return None
    try:
        return Generation.objects.get(pk=int(value))
    except (ValueError, Generation.DoesNotExist):
        return None


@require_POST
def generate(request):
    """POST /generate/ — prompt, style, model, size, variants, reference_image, parent_id, reference_generation_id."""
    session = None
    if request.POST.get("session_id"):
        session = ChatSession.objects.filter(pk=request.POST["session_id"]).first()
    session = session or ChatSession.objects.create()

    style = None
    if request.POST.get("style"):
        style = StyleLane.objects.filter(pk=request.POST["style"], is_active=True).first()

    upload = request.FILES.get("reference_image")
    if upload:
        try:
            validate_upload(upload)
        except UploadError as exc:
            user_msg = Message.objects.create(session=session, role=Message.USER, text=request.POST.get("prompt", ""))
            assistant = Message.objects.create(session=session, role=Message.ASSISTANT, error=str(exc))
            return _turn_response(request, session, user_msg, assistant)

    req = TurnRequest(
        prompt=request.POST.get("prompt", ""),
        style=style,
        model_name=request.POST.get("model", ""),
        size_key=request.POST.get("size", ""),
        variants=4 if request.POST.get("variants") in ("4", "on", "true") else 1,
        reference_upload=upload,
        reference_generation=_get_gen(request.POST.get("reference_generation_id")),
        parent_generation=_get_gen(request.POST.get("parent_id")),
    )
    user_msg, assistant = run_turn(session, req)
    return _turn_response(request, session, user_msg, assistant)


@require_POST
def regenerate_view(request, gen_id):
    gen = get_object_or_404(Generation, pk=gen_id)
    user_msg, assistant = regenerate(gen)
    return _turn_response(request, user_msg.session, user_msg, assistant)


def download(request, gen_id):
    gen = get_object_or_404(Generation, pk=gen_id)
    try:
        data = as_png_bytes(gen.image)
    except FileNotFoundError:
        raise Http404("Image file is missing from disk.")
    resp = HttpResponse(data, content_type="image/png")
    resp["Content-Disposition"] = f'attachment; filename="cartoon-{gen.pk}.png"'
    return resp


def cost_log(request):
    gens = Generation.objects.select_related("session").order_by("-created_at")[:500]
    by_model = {}
    month_start = guardrails.month_start()
    for g in Generation.objects.filter(created_at__gte=month_start):
        row = by_model.setdefault(g.model_name, {"count": 0, "cost": 0})
        row["count"] += 1
        row["cost"] += float(g.estimated_cost)
    ctx = _common_context()
    ctx.update({"gens": gens, "by_model": by_model, "month_start": month_start})
    return render(request, "cartoons/costs.html", ctx)


def cost_meter(request):
    return render(request, "cartoons/partials/_cost.html", _common_context())

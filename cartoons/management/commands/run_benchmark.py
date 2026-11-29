"""
python manage.py run_benchmark
Runs the benchmark prompt through 3 style lanes and saves everything into a new
"Benchmark" chat you can open in the sidebar. Costs ~$0.12 on the Fast model.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from cartoons.models import ChatSession, StyleLane
from cartoons.services.guardrails import price_for
from cartoons.services.pipeline import TurnRequest, run_turn

BENCHMARK_PROMPT = (
    "Political cartoon, editorial cartoon illustration, bold flat colors, clean ink lines, screen-print texture, "
    "vertical portrait composition. A tech CEO in a black leather jacket dragging a wooden cart labeled "
    "'AMERICA'S RETIREMENT SAVINGS' full of golden eggs toward a cliff edge, panicked savers gripping the cart, "
    "a woman in a red skirt and red heels at the right edge. Middle ground: a blue cargo ship labeled "
    "'DESTINATION: SINGAPORE' loaded with burning crates labeled 'AMERICAN INNOVATION', "
    "'U.S. PATENTS & TECHNOLOGY', 'THE NEXT GENERATION'. Background: billionaires in suits stuffing cash into "
    "pockets behind marble columns, a pardon auctioneer shouting 'PARDONS FOR SALE! WHO'S BIDDING?' next to a "
    "sign '$5 MILLION $10 MILLION $15 MILLION', crumbling burning Capitol dome and obelisk in the distance. "
    "All text spelled correctly, cartoonish, exaggerated expressions, no photorealism"
)

DEFAULT_LANES = ["political-cartoon-editorial", "flat-vector", "woodcut-black-and-white"]


class Command(BaseCommand):
    help = "Generate the benchmark prompt in 3 style lanes (results appear as a chat in the UI)."

    def add_arguments(self, parser):
        parser.add_argument("--lanes", nargs="+", default=DEFAULT_LANES, help="Style lane slugs")
        parser.add_argument("--model", default=settings.DEFAULT_MODEL, choices=list(settings.GEMINI_MODELS))
        parser.add_argument("--size", default="portrait", choices=list(settings.IMAGE_SIZES))

    def handle(self, *args, lanes, model, size, **opts):
        lane_objs = []
        for slug in lanes:
            lane = StyleLane.objects.filter(slug=slug).first()
            if not lane:
                raise CommandError(f"No style lane with slug '{slug}'. See /admin/cartoons/stylelane/.")
            lane_objs.append(lane)

        est = price_for(model) * len(lane_objs)
        self.stdout.write(f"Running benchmark on {model} in {len(lane_objs)} lanes (est. ${est:.2f})…")
        session = ChatSession.objects.create(title=f"Benchmark · {model} · {timezone.localtime():%b %d %H:%M}")

        ok = 0
        for lane in lane_objs:
            self.stdout.write(f"  → {lane.name} … ", ending="")
            self.stdout.flush()
            _, assistant = run_turn(
                session,
                TurnRequest(prompt=BENCHMARK_PROMPT, style=lane, model_name=model, size_key=size,
                            source="benchmark", display_text=f"[Benchmark · {lane.name}]\n{BENCHMARK_PROMPT}"),
            )
            if assistant.error:
                self.stdout.write(self.style.ERROR(f"failed: {assistant.error}"))
            else:
                for g in assistant.generations.all():
                    self.stdout.write(self.style.SUCCESS(f"saved {g.image.path}"))
                ok += 1

        self.stdout.write(f"\nDone: {ok}/{len(lane_objs)} succeeded.")
        self.stdout.write(f"Open http://127.0.0.1:8000/chat/{session.pk}/ to compare them side by side.")

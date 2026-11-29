"""
python manage.py generate_style_refs --yes
Bootstraps 2 reference images per style lane using Gemini, for lanes that have none.
You can replace them any time with real examples in Django admin (better results).
Cost: ~$0.04 per image on the Fast model (≈ $0.78 for all 10 lanes).
"""
import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from cartoons.models import Generation, StyleLane, StyleReference
from cartoons.services import gemini, guardrails, prompts
from cartoons.services.images import ext_for

SAMPLE_SCENES = [
    "A tired taxpayer hauling a giant piggy bank up a steep hill labeled 'COST OF LIVING'.",
    "A city-hall clerk buried under a towering pile of paperwork labeled 'RED TAPE', only his hand sticking out holding a 'NEXT!' sign.",
    "Two politicians in suits playing tug-of-war with a rope labeled 'BUDGET' over a puddle labeled 'SHUTDOWN'.",
]


class Command(BaseCommand):
    help = "Generate starter reference images for style lanes that have none (costs money)."

    def add_arguments(self, parser):
        parser.add_argument("--per-lane", type=int, default=2, choices=[1, 2, 3])
        parser.add_argument("--lane", action="append", help="Only this lane slug (repeatable)")
        parser.add_argument("--model", default=settings.DEFAULT_MODEL, choices=list(settings.GEMINI_MODELS))
        parser.add_argument("--force", action="store_true", help="Also add refs to lanes that already have some")
        parser.add_argument("--yes", action="store_true", help="Actually spend money")

    def handle(self, *args, per_lane, lane, model, force, yes, **opts):
        lanes = StyleLane.objects.filter(is_active=True)
        if lane:
            lanes = lanes.filter(slug__in=lane)
        todo = [l for l in lanes if force or not l.references.exists()]
        n = len(todo) * per_lane
        est = guardrails.price_for(model) * n
        if not todo:
            self.stdout.write("Every lane already has reference images. Use --force to add more.")
            return
        self.stdout.write(f"{n} images across {len(todo)} lanes on {model}, est. ${est:.2f}.")
        if not yes:
            self.stdout.write("Dry run. Re-run with --yes to generate.")
            return
        blocked = guardrails.check_allowed(model=model, n_images=n)
        if blocked:
            self.stdout.write(self.style.ERROR(blocked))
            return

        for l in todo:
            for i in range(per_lane):
                scene = SAMPLE_SCENES[i % len(SAMPLE_SCENES)]
                prompt = prompts.build_generation_prompt(scene=scene, prefix=l.prompt_prefix)
                try:
                    res = gemini.generate_image(model=model, prompt=prompt, aspect_ratio="4:5")
                except gemini.GeminiError as exc:
                    self.stdout.write(self.style.ERROR(f"{l.name}: {exc.user_message}"))
                    continue
                name = f"{uuid.uuid4().hex}{ext_for(res.mime_type)}"
                ref = StyleReference(lane=l, caption=f"Auto-generated sample: {scene[:120]}", sort_order=i)
                ref.image.save(name, ContentFile(res.data), save=True)
                gen = Generation(user_prompt=scene, final_prompt=prompt, style=l, style_name=l.name,
                                 model_name=model, aspect_ratio="4:5", source="style_ref",
                                 estimated_cost=guardrails.price_for(model))
                gen.image.save(name, ContentFile(res.data), save=True)
                self.stdout.write(self.style.SUCCESS(f"{l.name}: saved {ref.image.name}"))
        self.stdout.write("Done. Review them in /admin/cartoons/stylelane/ and swap in real examples where you like.")

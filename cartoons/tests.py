"""
Offline tests — Gemini is mocked, so these cost nothing and need no key.
    python manage.py test cartoons
"""
import io
import shutil
import tempfile
from decimal import Decimal
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from .models import ChatSession, Generation, Message, StyleLane, StyleReference
from .services import gemini

TMP_MEDIA = tempfile.mkdtemp()


def png_bytes(color=(200, 30, 30), size=(64, 80)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def fake_ok(**kwargs):
    return gemini.ImageResult(data=png_bytes(), mime_type="image/png", model=kwargs["model"])


@override_settings(MEDIA_ROOT=TMP_MEDIA, GEMINI_API_KEY="test-key", MONTHLY_BUDGET_USD=20, MAX_GENERATIONS_PER_HOUR=30)
class ChatFlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.session = ChatSession.objects.create()
        self.lane = StyleLane.objects.get(slug="political-cartoon-editorial")

    def post(self, **data):
        data.setdefault("session_id", self.session.pk)
        return self.client.post("/generate/", data, HTTP_HX_REQUEST="true")

    def test_seeded_lanes(self):
        self.assertEqual(StyleLane.objects.count(), 10)

    def test_chat_page_renders(self):
        r = self.client.get(f"/chat/{self.session.pk}/")
        self.assertContains(r, "Political Cartoon Editorial")
        self.assertContains(r, "gemini-3-pro-image")
        self.assertNotContains(r, "test-key")  # key never reaches the browser

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_generate_creates_row_file_and_bubble(self, m):
        r = self.post(prompt="A senator juggling flaming budgets", style=self.lane.pk, model="gemini-2.5-flash-image", size="portrait")
        self.assertEqual(r.status_code, 200)
        g = Generation.objects.get()
        self.assertEqual(g.model_name, "gemini-2.5-flash-image")
        self.assertEqual(g.aspect_ratio, "4:5")
        self.assertEqual(g.estimated_cost, Decimal("0.0390"))
        self.assertEqual(g.session, self.session)
        self.assertEqual(g.style_name, "Political Cartoon Editorial")
        self.assertRegex(g.image.name, r"^cartoons/\d{4}-\d{2}-\d{2}/")
        self.assertContains(r, g.image.url)
        self.assertContains(r, 'id="cost-meter"')  # OOB cost update
        kw = m.call_args.kwargs
        self.assertIn("ART STYLE:", kw["prompt"])
        self.assertIn("no photorealism", kw["prompt"])
        self.assertIn("A senator juggling", kw["prompt"])

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_style_refs_and_upload_attached(self, m):
        for _ in range(2):
            ref = StyleReference(lane=self.lane)
            ref.image.save("r.png", ContentFile(png_bytes((0, 0, 200))), save=True)
        up = SimpleUploadedFile("char.png", png_bytes((0, 200, 0)), content_type="image/png")
        self.post(prompt="Scene", style=self.lane.pk, reference_image=up)
        kw = m.call_args.kwargs
        self.assertEqual(len(kw["images"]), 3)
        self.assertIn("first 2 attached image(s)", kw["prompt"])
        self.assertIn("USER REFERENCE", kw["prompt"])

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_four_variants(self, m):
        self.post(prompt="Scene", variants="4")
        self.assertEqual(Generation.objects.count(), 4)
        self.assertEqual(m.call_count, 4)

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_edit_sends_parent_image_and_keeps_chain(self, m):
        self.post(prompt="Original", style=self.lane.pk, size="landscape")
        parent = Generation.objects.get()
        m.reset_mock()
        self.post(prompt="fix the crate text to say TECHNOLOGY, change nothing else", parent_id=parent.pk, style=self.lane.pk)
        child = Generation.objects.exclude(pk=parent.pk).get()
        self.assertEqual(child.parent, parent)
        self.assertEqual(child.aspect_ratio, "3:2")  # keeps parent's shape
        kw = m.call_args.kwargs
        self.assertEqual(len(kw["images"]), 1)  # parent only, no style refs
        self.assertIn("EDIT the first attached image", kw["prompt"])
        self.assertIn("TECHNOLOGY", kw["prompt"])
        # second edit on the edit -> chain of 3
        self.post(prompt="make the ship red", parent_id=child.pk)
        self.assertEqual(Generation.objects.latest("id").parent.parent, parent)

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_regenerate_and_download(self, m):
        self.post(prompt="Scene", style=self.lane.pk, model="gemini-3-pro-image")
        g = Generation.objects.get()
        r = self.client.post(f"/regenerate/{g.pk}/", HTTP_HX_REQUEST="true")
        self.assertEqual(r.status_code, 200)
        g2 = Generation.objects.latest("id")
        self.assertNotEqual(g2.pk, g.pk)
        self.assertEqual(g2.model_name, "gemini-3-pro-image")
        self.assertEqual(g2.estimated_cost, Decimal("0.1340"))
        d = self.client.get(f"/download/{g.pk}/")
        self.assertEqual(d["Content-Type"], "image/png")
        self.assertIn("attachment", d["Content-Disposition"])

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_use_as_reference(self, m):
        self.post(prompt="Character sheet of a grumpy elephant")
        g = Generation.objects.get()
        self.post(prompt="That elephant at a podium", reference_generation_id=g.pk, style="")
        self.assertEqual(len(m.call_args.kwargs["images"]), 1)

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_budget_hard_stop(self, m):
        with override_settings(MONTHLY_BUDGET_USD=0.05):
            self.post(prompt="one")  # 0.039 ok
            r = self.post(prompt="two")  # would exceed
        self.assertEqual(Generation.objects.count(), 1)
        self.assertContains(r, "Monthly budget reached")
        self.assertEqual(m.call_count, 1)

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_rate_limit(self, m):
        with override_settings(MAX_GENERATIONS_PER_HOUR=5):
            self.post(prompt="a", variants="4")
            r = self.post(prompt="b", variants="4")
        self.assertContains(r, "Rate limit")
        self.assertEqual(Generation.objects.count(), 4)

    @mock.patch("cartoons.services.gemini.generate_image",
                side_effect=gemini.GeminiError("Gemini's safety filter blocked this request."))
    def test_blocked_prompt_is_friendly(self, m):
        r = self.post(prompt="something blocked")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "safety filter blocked")
        self.assertEqual(Generation.objects.count(), 0)

    def test_missing_key_is_friendly(self):
        with override_settings(GEMINI_API_KEY=""):
            r = self.post(prompt="anything")
            page = self.client.get(f"/chat/{self.session.pk}/")
        self.assertContains(r, "No Gemini API key found")
        self.assertContains(page, "No Gemini API key found")

    def test_bad_upload_is_friendly(self):
        up = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        r = self.post(prompt="x", reference_image=up)
        self.assertContains(r, "doesn&#x27;t look like an image")

    @mock.patch("cartoons.services.gemini.generate_image", side_effect=fake_ok)
    def test_json_api_and_history(self, m):
        r = self.client.post("/generate/", {"prompt": "json please", "session_id": self.session.pk})
        data = r.json()
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["images"]), 1)
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "json please")
        page = self.client.get(f"/chat/{self.session.pk}/")
        self.assertContains(page, data["images"][0]["url"])
        self.assertContains(self.client.get("/costs/"), "json please")


class GeminiResponseParsingTests(TestCase):
    """Exercises the real generate_image() against fake SDK responses."""

    def _resp(self, parts=None, finish="STOP", block=None):
        from google.genai import types

        cand = types.Candidate(content=types.Content(role="model", parts=parts or []), finish_reason=finish)
        fb = types.GenerateContentResponsePromptFeedback(block_reason=block) if block else None
        return types.GenerateContentResponse(candidates=[cand] if parts is not None else [], prompt_feedback=fb)

    def _run(self, resp):
        client = mock.MagicMock()
        client.models.generate_content.return_value = resp
        with override_settings(GEMINI_API_KEY="k"), mock.patch("cartoons.services.gemini._client", return_value=client):
            return gemini.generate_image(model="gemini-3-pro-image", prompt="p", aspect_ratio="4:5"), client

    def test_reads_image_and_skips_thoughts(self):
        from google.genai import types

        parts = [
            types.Part(inline_data=types.Blob(data=b"draft", mime_type="image/png"), thought=True),
            types.Part(inline_data=types.Blob(data=b"final", mime_type="image/png")),
        ]
        res, client = self._run(self._resp(parts))
        self.assertEqual(res.data, b"final")
        cfg = client.models.generate_content.call_args.kwargs["config"]
        self.assertEqual(cfg.image_config.image_size, "2K")
        self.assertEqual(cfg.image_config.aspect_ratio, "4:5")

    def test_text_only_refusal(self):
        from google.genai import types

        with self.assertRaises(gemini.GeminiError) as ctx:
            self._run(self._resp([types.Part(text="I can't draw that.")], finish="IMAGE_SAFETY"))
        self.assertIn("image safety filter", ctx.exception.user_message)
        self.assertIn("I can't draw that", ctx.exception.user_message)

    def test_prompt_blocked(self):
        with self.assertRaises(gemini.GeminiError) as ctx:
            self._run(self._resp(None, block="PROHIBITED_CONTENT"))
        self.assertIn("prohibited", ctx.exception.user_message)

    def test_404_model(self):
        from google.genai import errors

        client = mock.MagicMock()
        client.models.generate_content.side_effect = errors.ClientError(404, {"error": {"message": "not found", "status": "NOT_FOUND"}})
        with override_settings(GEMINI_API_KEY="k"), mock.patch("cartoons.services.gemini._client", return_value=client):
            with self.assertRaises(gemini.GeminiError) as ctx:
                gemini.generate_image(model="gemini-3-pro-image-preview", prompt="p")
        self.assertIn("isn't available to your key", ctx.exception.user_message)

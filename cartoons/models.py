import uuid
from pathlib import Path

from django.db import models
from django.utils import timezone


def _dated(prefix, filename):
    ext = Path(filename).suffix.lower() or ".png"
    return f"{prefix}/{timezone.localdate():%Y-%m-%d}/{uuid.uuid4().hex[:12]}{ext}"


def cartoon_upload_path(instance, filename):
    return _dated("cartoons", filename)


def user_upload_path(instance, filename):
    return _dated("uploads", filename)


def style_ref_path(instance, filename):
    ext = Path(filename).suffix.lower() or ".png"
    return f"style_refs/{instance.lane.slug}/{uuid.uuid4().hex[:10]}{ext}"


class StyleLane(models.Model):
    """A saved style: a prompt prefix plus up to 3 reference images. Edit in Django admin."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    prompt_prefix = models.TextField(
        help_text="Prepended to every prompt in this lane. Describe the art style, not the subject."
    )
    sort_order = models.PositiveIntegerField(default=100)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class StyleReference(models.Model):
    lane = models.ForeignKey(StyleLane, on_delete=models.CASCADE, related_name="references")
    image = models.ImageField(upload_to=style_ref_path)
    caption = models.CharField(max_length=200, blank=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.lane.name} ref #{self.pk}"


class ChatSession(models.Model):
    title = models.CharField(max_length=120, default="New chat")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.title


class Message(models.Model):
    USER = "user"
    ASSISTANT = "assistant"
    ROLE_CHOICES = [(USER, "User"), (ASSISTANT, "Assistant")]

    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    text = models.TextField(blank=True)
    error = models.TextField(blank=True, help_text="Plain-English error shown in the chat, if any.")

    # Request settings (stored on the user message so Regenerate can replay them)
    style = models.ForeignKey(StyleLane, null=True, blank=True, on_delete=models.SET_NULL)
    model_name = models.CharField(max_length=80, blank=True)
    size_key = models.CharField(max_length=20, blank=True)
    variants = models.PositiveSmallIntegerField(default=1)
    reference_upload = models.ImageField(upload_to=user_upload_path, null=True, blank=True)
    reference_generation = models.ForeignKey(
        "Generation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    parent_generation = models.ForeignKey(
        "Generation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Set when this message edits an earlier image.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    @property
    def is_edit(self):
        return self.parent_generation_id is not None


class Generation(models.Model):
    """One generated image. One row per image, including each of 4 variants."""

    SOURCE_CHOICES = [
        ("chat", "Chat"),
        ("benchmark", "Benchmark"),
        ("style_ref", "Style reference bootstrap"),
        ("test", "Test script"),
    ]

    session = models.ForeignKey(
        ChatSession, null=True, blank=True, on_delete=models.SET_NULL, related_name="generations"
    )
    request_message = models.ForeignKey(
        Message, null=True, blank=True, on_delete=models.SET_NULL, related_name="request_generations"
    )
    message = models.ForeignKey(
        Message, null=True, blank=True, on_delete=models.CASCADE, related_name="generations"
    )
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="edits",
        help_text="The image this one was edited from (edit chain).",
    )
    user_prompt = models.TextField()
    final_prompt = models.TextField()
    style = models.ForeignKey(StyleLane, null=True, blank=True, on_delete=models.SET_NULL)
    style_name = models.CharField(max_length=80, blank=True)
    model_name = models.CharField(max_length=80)
    aspect_ratio = models.CharField(max_length=10)
    image = models.ImageField(upload_to=cartoon_upload_path)
    estimated_cost = models.DecimalField(max_digits=8, decimal_places=4, default=0)
    variant_index = models.PositiveSmallIntegerField(default=0)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="chat")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"#{self.pk} {self.model_name} {self.created_at:%Y-%m-%d %H:%M}"

    @property
    def is_edit(self):
        return self.parent_id is not None

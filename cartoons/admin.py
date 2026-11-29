from django.contrib import admin
from django.utils.html import format_html

from .models import ChatSession, Generation, Message, StyleLane, StyleReference


def thumb(image, size=90):
    if not image:
        return "—"
    return format_html('<img src="{}" style="max-height:{}px;max-width:{}px;border-radius:4px">', image.url, size, size)


class StyleReferenceInline(admin.TabularInline):
    model = StyleReference
    extra = 1
    max_num = 3
    fields = ("preview", "image", "caption", "sort_order")
    readonly_fields = ("preview",)

    def preview(self, obj):
        return thumb(obj.image)


@admin.register(StyleLane)
class StyleLaneAdmin(admin.ModelAdmin):
    list_display = ("name", "sort_order", "is_active", "ref_count")
    list_editable = ("sort_order", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [StyleReferenceInline]

    def ref_count(self, obj):
        return obj.references.count()

    ref_count.short_description = "Reference images"


@admin.register(Generation)
class GenerationAdmin(admin.ModelAdmin):
    list_display = ("id", "preview", "created_at", "model_name", "style_name", "estimated_cost", "source", "session", "parent")
    list_filter = ("model_name", "style_name", "source", "created_at")
    search_fields = ("user_prompt", "final_prompt")
    readonly_fields = ("preview_large", "created_at")
    date_hierarchy = "created_at"

    def preview(self, obj):
        return thumb(obj.image, 60)

    def preview_large(self, obj):
        return thumb(obj.image, 400)


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    fields = ("role", "text", "error", "model_name", "parent_generation", "created_at")
    readonly_fields = fields
    can_delete = False


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "updated_at")
    inlines = [MessageInline]

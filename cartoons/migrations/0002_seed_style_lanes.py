"""Seeds the 10 default style lanes. Edit or add more in Django admin afterwards."""
from django.db import migrations

LANES = [
    ("Political Cartoon Editorial", "political-cartoon-editorial",
     "Classic American newspaper editorial political cartoon: bold confident ink linework, exaggerated "
     "caricature proportions (oversized heads, expressive faces), clear visual metaphors, labeled objects "
     "with hand-lettered ALL-CAPS text, bold flat colors, light crosshatch shading, subtle screen-print texture."),
    ("Flat Vector", "flat-vector",
     "Flat vector illustration: clean geometric shapes, uniform thin outlines or none, a limited bold color "
     "palette, no gradients, crisp edges, modern infographic-poster look, simple cartoon characters with "
     "exaggerated expressions, clean sans-serif lettering on labels."),
    ("Woodcut Black-and-White", "woodcut-black-and-white",
     "Black-and-white woodcut print: high-contrast carved lines, large solid black areas, gouged white "
     "highlights, visible wood-grain texture, parallel hatching for shading, no color and no gray tones, "
     "vintage broadside cartoon feel with carved block lettering."),
    ("Ink and Watercolor", "ink-and-watercolor",
     "Loose pen-and-ink drawing with watercolor washes: expressive scratchy ink lines, translucent watercolor "
     "color bleeding slightly past the lines, white paper showing through, soft wet-in-wet backgrounds, "
     "classic magazine-cartoon feel, hand-lettered captions."),
    ("Charcoal", "charcoal",
     "Charcoal drawing on textured paper: smudged tonal shading, bold dark gestural strokes, monochrome "
     "blacks and grays with visible paper tooth, dramatic exaggerated caricature, rough hand lettering."),
    ("Pastel", "pastel",
     "Soft chalk pastel illustration on toned paper: powdery textured strokes, blended soft colors, visible "
     "pastel grain, gentle highlights, whimsical exaggerated cartoon characters, chalky hand lettering."),
    ("Gouache", "gouache",
     "Opaque gouache painting: flat matte color shapes, visible brushstrokes, rich saturated mid-century "
     "illustration palette, slightly rough painted edges, storybook editorial-cartoon feel, painted lettering."),
    ("Linocut", "linocut",
     "Linocut relief print: bold carved shapes, two or three flat ink colors (black plus one or two accents), "
     "slight ink misregistration, rough carved edges and texture, strong graphic poster composition, carved lettering."),
    ("Pop Art", "pop-art",
     "1960s pop-art comic style: thick black outlines, Ben-Day halftone dots, bright primary colors, dramatic "
     "comic-book expressions, bold comic lettering and speech balloons, punchy graphic composition."),
    ("Vintage Halftone", "vintage-halftone",
     "Vintage 1940s-50s printed newspaper cartoon: coarse halftone-dot shading, slightly yellowed newsprint, "
     "muted limited inks, slight print-registration offset, retro hand-drawn lettering, aged print texture."),
]


def seed(apps, schema_editor):
    StyleLane = apps.get_model("cartoons", "StyleLane")
    for i, (name, slug, prefix) in enumerate(LANES):
        StyleLane.objects.update_or_create(
            slug=slug, defaults={"name": name, "prompt_prefix": prefix, "sort_order": (i + 1) * 10}
        )


def unseed(apps, schema_editor):
    apps.get_model("cartoons", "StyleLane").objects.filter(slug__in=[s for _, s, _ in LANES]).delete()


class Migration(migrations.Migration):
    dependencies = [("cartoons", "0001_initial")]
    operations = [migrations.RunPython(seed, unseed)]

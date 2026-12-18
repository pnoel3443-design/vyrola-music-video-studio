"""Editorial social publish-copy generator (title, hook, description, hashtags).

Generates native editorial copy for 5 platforms (``youtube``, ``tiktok``,
``instagram``, ``linkedin``, ``x``) in the requested **content language**
(``fr``, ``en``, ``es``, ``de``, ``it``, ``pt``) — strictly independent from
the application's UI language.

Quality rules:
- Never copies a raw user technical prompt verbatim (strips ``sans texte``,
  ``sans logo``, ``sans narration``, ``mouvement caméra lent``, ``photoréaliste``,
  etc. before composing).
- Never injects ``#VYROLA`` / ``#vyrola`` or unsolicited brand promotion.
- Uses local Ollama when available and requested; falls back cleanly to
  structured editorial templates offline.
- Deduplicates hashtags (case-insensitive, accent-normalized).
"""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from . import ollama as ollama_mod
from . import safety as safety_mod

PLATFORMS: dict[str, dict[str, Any]] = {
    "youtube": {"label": "YouTube", "title_max": 95, "desc_max": 1200, "tag_count": 6},
    "tiktok": {"label": "TikTok", "title_max": 80, "desc_max": 350, "tag_count": 6},
    "instagram": {"label": "Instagram", "title_max": 80, "desc_max": 600, "tag_count": 8},
    "linkedin": {"label": "LinkedIn", "title_max": 110, "desc_max": 900, "tag_count": 4},
    "x": {"label": "X", "title_max": 100, "desc_max": 240, "tag_count": 3},
}

LANG_NAMES = {
    "fr": "French",
    "en": "English",
    "es": "Spanish",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "nl": "Dutch",
    "pl": "Polish",
    "ar": "Arabic",
    "zh": "Chinese",
    "ja": "Japanese",
    "ko": "Korean",
}

_PROMPT_DIRECTIVES_RE = re.compile(
    r"\b(?:une?\s+vidéo\s+(?:publicitaire\s+)?(?:photoréaliste\s+)?d['’]?|"
    r"vidéo\s+publicitaire|photoréaliste|photorealistic|hyperrealistic|cinematic\s+video|"
    r"mouvement(?:s)?\s+(?:de\s+)?caméra\s+(?:lent|rapide|doux|fluide)|"
    r"caméra\s+(?:lente?|rapide|fixe)|slow\s+(?:camera|dolly|motion|orbit|pan)(?:\s+move(?:ment)?)?|"
    r"sans\s+(?:texte|logos?|narration|voix(?:\s*off)?|filigrane|personne|humains?|sous-titres)|"
    r"no\s+(?:text|logos?|narration|voice(?:\s*over)?|watermark|people|humans?|subtitles?)|"
    r"4k|8k|hd|720p|1080p|uhd|hdr|35mm|anamorphic|dolly[\s-]in|shot|prompt)\b",
    re.I,
)

_STOPWORDS = {
    "avec", "dans", "pour", "sans", "plus", "tres", "très", "cette", "vous", "nous", "mais",
    "une", "des", "les", "aux", "sur", "par", "est", "sont", "qui", "que", "quoi", "dont",
    "video", "vidéo", "publicitaire", "photorealiste", "photoréaliste", "film", "clip",
    "the", "and", "for", "with", "that", "this", "from", "your", "our", "into", "about",
    "slow", "fast", "camera", "shot", "lens", "style", "look", "create", "make", "vyrola",
    "una", "con", "para", "del", "las", "los", "por", "der", "die", "das", "und", "mit", "ein",
    "della", "delle", "degli", "com", "uma", "nao",
}

_TOPIC_TAGS: dict[str, dict[str, list[str]]] = {
    "vehicle": {
        "fr": ["#automobile", "#voiture", "#voitureDeSport", "#designAuto", "#luxe", "#moteur"],
        "en": ["#automotive", "#sportscar", "#carDesign", "#luxuryCars", "#supercar", "#cars"],
        "es": ["#automovil", "#deportivo", "#autos", "#lujo", "#diseno"],
        "de": ["#automobil", "#sportwagen", "#autodesign", "#luxus"],
        "it": ["#automobile", "#autoSportive", "#designAuto", "#lusso"],
        "pt": ["#automovel", "#carroEsportivo", "#design", "#luxo"],
    },
    "product": {
        "fr": ["#produit", "#design", "#nouveaute", "#savoirFaire", "#qualite", "#lifestyle"],
        "en": ["#productDesign", "#craftsmanship", "#launch", "#minimalism", "#quality", "#lifestyle"],
    },
    "food": {
        "fr": ["#cuisine", "#gastronomie", "#recette", "#faitMaison", "#gourmand", "#saveurs"],
        "en": ["#cooking", "#gastronomy", "#recipe", "#homemade", "#foodie", "#flavors"],
    },
    "architecture": {
        "fr": ["#architecture", "#interieur", "#designInterieur", "#patrimoine", "#esthetique"],
        "en": ["#architecture", "#interiorDesign", "#modernDesign", "#spaces", "#aesthetic"],
    },
    "landscape": {
        "fr": ["#nature", "#paysage", "#voyage", "#evasion", "#decouverte", "#pleinAir"],
        "en": ["#nature", "#landscape", "#travel", "#explore", "#outdoors", "#scenery"],
    },
    "animal": {
        "fr": ["#faune", "#animaux", "#nature", "#vieSauvage", "#documentaire"],
        "en": ["#wildlife", "#animals", "#nature", "#documentary", "#outdoors"],
    },
    "person": {
        "fr": ["#creation", "#portrait", "#histoire", "#culture", "#inspiration"],
        "en": ["#storytelling", "#portrait", "#creative", "#culture", "#inspiration"],
    },
    "general": {
        "fr": ["#creation", "#cinema", "#visuel", "#inspiration", "#storytelling", "#art"],
        "en": ["#filmmaking", "#visuals", "#creative", "#inspiration", "#storytelling", "#art"],
    },
}

_PLATFORM_TAGS: dict[str, dict[str, list[str]]] = {
    "youtube": {"fr": ["#youtube", "#courtMetrage"], "en": ["#youtube", "#shortfilm"]},
    "tiktok": {"fr": ["#tiktok", "#decouverte"], "en": ["#tiktok", "#discover"]},
    "instagram": {"fr": ["#reels", "#instagram"], "en": ["#reels", "#instagram"]},
    "linkedin": {"fr": ["#communication", "#branding"], "en": ["#marketing", "#branding"]},
    "x": {"fr": ["#video"], "en": ["#video"]},
}


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _clean_editorial_subject(brief: str, title: str) -> str:
    """Remove camera/negative/format directives so we never echo a raw prompt."""
    src = (brief or title or "").strip()
    cleaned = _PROMPT_DIRECTIVES_RE.sub(" ", src)
    cleaned = re.sub(r"\s*,\s*,+", ", ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = cleaned.strip(" ,.;:-–—\"'«»")
    # Remove trailing dangling prepositions (e.g. "de", "d'", "avec")
    cleaned = re.sub(r"\b(?:de|du|des|d['’]|avec|et|en|dans|of|and|with|in)\s*$", "", cleaned, flags=re.I).strip(" ,.;:-")
    return cleaned or (title or "Nouvelle création").strip()


def _dedupe_hashtags(candidates: list[str], limit: int) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in candidates:
        tag = raw.strip()
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = "#" + tag
        body = re.sub(r"[^\w]", "", tag[1:], flags=re.UNICODE)
        if len(body) < 2:
            continue
        norm = _strip_accents(body).lower()
        if norm in ("vyrola", "vyrolastudio", "vyrolaultimate", "nexora", "aivideo", "prompt"):
            continue
        if norm in seen:
            continue
        seen.add(norm)
        out.append(f"#{body}")
        if len(out) >= limit:
            break
    return out


def _extract_keyword_tags(text: str, limit: int = 4) -> list[str]:
    words = re.findall(r"[^\W\d_]{2,}", text or "", flags=re.UNICODE)
    out: list[str] = []
    for w in words:
        if w.isascii() and len(w) < 4:
            continue
        if _strip_accents(w).lower() not in _STOPWORDS:
            out.append(f"#{w.lower()}")
        if len(out) >= limit * 2:
            break
    return out[:limit]


def _normalize_lang(lang: str) -> str:
    code = (lang or "fr").strip().lower().split("-")[0].split("_")[0]
    return code if code in LANG_NAMES else "en"


def _fallback_copy(subject_phrase: str, subject_kind: str, platform: str, lang: str,
                   tone: str, title_hint: str, tags: list[str]) -> dict[str, str]:
    cap = subject_phrase[0].upper() + subject_phrase[1:] if subject_phrase else ""
    short_title = (title_hint or "").strip()
    if short_title and short_title.lower() in ("magic create", "vyrola", "nouveau projet", "new project"):
        short_title = ""
    if lang == "fr":
        hooks = {
            "vehicle": "Chaque ligne, chaque reflet raconte la précision.",
            "product": "Pensé dans les moindres détails, révélé sous la lumière juste.",
            "food": "La texture, la chaleur et l'essentiel du goût en quelques secondes.",
            "architecture": "Quand la lumière sculpte l'espace et la matière.",
            "landscape": "Prendre le temps de contempler l'instant.",
            "animal": "Un regard calme et authentique sur le vivant.",
            "person": "Un moment capturé avec justesse et simplicité.",
            "general": "L'essentiel de l'image, sans artifice.",
        }
        title_map = {
            "vehicle": f"L'élégance en mouvement : {short_title or subject_phrase.lower()}",
            "product": f"Focus design — {short_title or cap}",
            "food": f"Saveurs à l'image — {short_title or cap}",
            "architecture": f"Lumière et volumes — {short_title or cap}",
            "landscape": f"Évasion — {short_title or cap}",
            "animal": f"Instant sauvage — {short_title or cap}",
            "person": f"Portrait — {short_title or cap}",
            "general": short_title or f"Regard sur {subject_phrase.lower()}",
        }
        cta = {
            "youtube": "Partagez votre avis en commentaire et abonnez-vous pour les prochaines réalisations.",
            "tiktok": "Dites-nous ce que vous en pensez en commentaire.",
            "instagram": "Enregistrez ce post si l'ambiance vous inspire.",
            "linkedin": "Quelle place accordez-vous à la direction artistique dans vos projets visuels ?",
            "x": "Votre avis ?",
        }[platform]
        hook = hooks.get(subject_kind, hooks["general"])
        title = title_map.get(subject_kind, short_title or cap)
        if platform == "x":
            desc = f"{hook} {cap}."
        elif platform == "linkedin":
            desc = f"{hook}\n\nPrésentation visuelle dédiée à {subject_phrase.lower()}, travaillée sur les matières, la lumière et le rythme.\n\n{cta}"
        else:
            desc = f"{hook}\n\nDécouvrez {subject_phrase.lower()} dans une atmosphère soignée et épurée.\n\n{cta}"
    elif lang == "es":
        hook = "Cada detalle y cada reflejo cuentan una historia."
        title = short_title or f"Enfoque visual: {cap}"
        desc = f"{hook}\n\nDescubre {subject_phrase.lower()} con una dirección visual cuidada y elegante."
    elif lang == "de":
        hook = "Jede Linie und jedes Lichtdetail zählt."
        title = short_title or f"Visueller Fokus: {cap}"
        desc = f"{hook}\n\nEin ruhiger, präziser Blick auf {subject_phrase.lower()}."
    elif lang == "it":
        hook = "Ogni dettaglio e ogni riflesso raccontano un'atmosfera."
        title = short_title or f"Sguardo su {cap}"
        desc = f"{hook}\n\nScopri {subject_phrase.lower()} in una luce naturale e ricercata."
    elif lang == "pt":
        hook = "Cada detalhe e cada reflexo revelam a essência."
        title = short_title or f"Em destaque: {cap}"
        desc = f"{hook}\n\nDescubra {subject_phrase.lower()} com estética limpa e envolvente."
    elif lang == "nl":
        hook = "Elk detail en elke lichtreflectie telt."
        title = short_title or f"In beeld: {cap}"
        desc = f"{hook}\n\nOntdek {subject_phrase.lower()} in een rustige, verzorgde visuele stijl."
    elif lang == "pl":
        hook = "Każdy detal i każde odbicie światła tworzą nastrój."
        title = short_title or f"W kadrze: {cap}"
        desc = f"{hook}\n\nOdkryj {subject_phrase.lower()} w dopracowanej, czystej oprawie wizualnej."
    elif lang == "ar":
        hook = "كل تفصيل وكل انعكاس ضوئي يروي حكاية."
        title = short_title or f"نظرة عن قرب: {cap}"
        desc = f"{hook}\n\nاكتشف {subject_phrase} بإخراج بصري أنيق ومتوازن."
    elif lang == "zh":
        hook = "每一处细节与光影都值得细看。"
        title = short_title or f"视觉聚焦：{cap}"
        desc = f"{hook}\n\n在克制而精致的光影中感受{subject_phrase}。"
    elif lang == "ja":
        hook = "細部と光のきらめきが物語を語ります。"
        title = short_title or f"注目シーン：{cap}"
        desc = f"{hook}\n\n洗練された映像美で{subject_phrase}をご覧ください。"
    elif lang == "ko":
        hook = "모든 디테일과 빛의 반사가 분위기를 완성합니다."
        title = short_title or f"시선 집중: {cap}"
        desc = f"{hook}\n\n정제된 영상미로 {subject_phrase}를 만나보세요."
    else:
        hooks_en = {
            "vehicle": "Every contour and reflection shaped for presence.",
            "product": "Crafted down to the finest detail, framed in clean light.",
            "food": "Warmth, texture, and flavor distilled into a single moment.",
            "architecture": "Where natural light sculpts space and stone.",
            "landscape": "A quiet pause inside the scenery.",
            "animal": "A calm, authentic glimpse of wildlife.",
            "person": "A moment captured with clarity and poise.",
            "general": "Clean visual storytelling, free of distractions.",
        }
        title_en = {
            "vehicle": f"Presence in motion — {short_title or cap}",
            "product": f"Design in focus — {short_title or cap}",
            "food": f"Taste in frame — {short_title or cap}",
            "architecture": f"Light & form — {short_title or cap}",
            "landscape": f"Escape — {short_title or cap}",
            "animal": f"Wild moment — {short_title or cap}",
            "person": f"Spotlight — {short_title or cap}",
            "general": short_title or f"Spotlight: {cap}",
        }
        cta_en = {
            "youtube": "Share your thoughts below and subscribe for more visual stories.",
            "tiktok": "Let us know what stands out to you in the comments.",
            "instagram": "Save this reel if the aesthetic inspires you.",
            "linkedin": "How do you approach visual restraint and lighting in your brand films?",
            "x": "Thoughts?",
        }[platform]
        hook = hooks_en.get(subject_kind, hooks_en["general"])
        title = title_en.get(subject_kind, short_title or cap)
        if platform == "x":
            desc = f"{hook} {cap}."
        else:
            desc = f"{hook}\n\nA closer look at {subject_phrase.lower()}, built around natural light, texture, and calm pacing.\n\n{cta_en}"

    spec = PLATFORMS[platform]
    title = title[: spec["title_max"]].rstrip(" ,;:-")
    desc = desc[: spec["desc_max"]].strip()
    return {"title": title, "hook": hook, "description": desc}


def generate_publish_copy(
    *,
    brief: str = "",
    title: str = "",
    platform: str = "youtube",
    language: str = "fr",
    tone: str = "editorial",
    use_ollama: bool = True,
    ollama_model: str | None = None,
) -> dict[str, Any]:
    """Generate clean editorial title, hook, description and hashtags (never #VYROLA)."""
    from .prompt_optimizer import detect_subject_and_constraints

    raw = f"{title} {brief}".strip()
    if raw:
        check = safety_mod.check_text(raw, stage="publish_copy")
        if not check.allowed:
            raise ValueError(f"{check.message_fr} / {check.message_en}")

    plat = (platform or "youtube").strip().lower()
    if plat not in PLATFORMS:
        plat = "youtube"
    lang = _normalize_lang(language)
    spec = PLATFORMS[plat]
    analysis = detect_subject_and_constraints(brief or title)
    subject_kind = analysis["subject"]
    subject_phrase = _clean_editorial_subject(brief, title)

    topic_pool = _TOPIC_TAGS.get(subject_kind, _TOPIC_TAGS["general"])
    base_tags = list(topic_pool.get(lang) or topic_pool.get("en", []))
    plat_pool = _PLATFORM_TAGS.get(plat, {})
    base_tags += list(plat_pool.get(lang) or plat_pool.get("en", []))
    kw_tags = _extract_keyword_tags(subject_phrase, limit=4)
    hashtags = _dedupe_hashtags(base_tags[:3] + kw_tags + base_tags[3:], spec["tag_count"])

    copy = _fallback_copy(subject_phrase, subject_kind, plat, lang, tone, title, hashtags)
    generator = "deterministic"

    if use_ollama and subject_phrase:
        try:
            model = ollama_model or ollama_mod.detect(timeout=0.5).get("suggested_model")
            if model:
                lang_name = LANG_NAMES[lang]
                prompt = (
                    f"Write native, natural {lang_name} social media copy for {spec['label']} (tone: {tone}).\n"
                    f"Topic: {subject_phrase}\n"
                    f"Rules:\n"
                    f"- Do NOT copy the prompt or camera instructions verbatim.\n"
                    f"- Do NOT include #VYROLA, #AI, or any software name.\n"
                    f"- Return ONLY valid JSON with keys: title (<= {spec['title_max']} chars), "
                    f"hook (1 short punchy sentence), description (<= {spec['desc_max']} chars, no hashtags inside), "
                    f"hashtags (array of {spec['tag_count']} relevant topic hashtags starting with #).\n"
                )
                resp = ollama_mod.generate(
                    model, prompt,
                    system="You are a senior social media copywriter. Return strict JSON only.",
                    timeout=35.0,
                )
                if resp:
                    m = re.search(r"\{.*\}", resp, re.S)
                    if m:
                        data = json.loads(m.group(0))
                        t_out = str(data.get("title") or "").strip()[: spec["title_max"]]
                        h_out = str(data.get("hook") or "").strip()[: 200]
                        d_out = str(data.get("description") or "").strip()[: spec["desc_max"]]
                        raw_tags = data.get("hashtags") if isinstance(data.get("hashtags"), list) else []
                        if t_out and d_out:
                            sc = safety_mod.check_text(f"{t_out} {h_out} {d_out}", stage="publish_copy")
                            if sc.allowed:
                                copy = {"title": t_out, "hook": h_out or copy["hook"], "description": d_out}
                                if raw_tags:
                                    cleaned_tags = _dedupe_hashtags([str(x) for x in raw_tags] + hashtags, spec["tag_count"])
                                    if cleaned_tags:
                                        hashtags = cleaned_tags
                                generator = f"ollama:{model}"
        except Exception:                                     # noqa: BLE001
            generator = "deterministic"

    return {
        "platform": plat,
        "language": lang,
        "tone": tone,
        "subject": subject_kind,
        "title": copy["title"],
        "hook": copy["hook"],
        "description": copy["description"],
        "hashtags": hashtags,
        "hashtags_text": " ".join(hashtags),
        "generator": generator,
    }

"""MAGIC SOCIAL CONTENT ENGINE — multilingual titles, descriptions, hashtags & copy-ready packs.

Lot B Phase 8 upgrades (preserving full backwards compatibility with Lot A):
- 9 official destinations: ``tiktok``, ``youtube``, ``youtube_shorts``,
  ``instagram_reels``, ``instagram_post``, ``facebook_reels``, ``facebook_post``,
  ``linkedin``, ``x`` (plus aliases ``instagram`` -> ``instagram_reels``,
  ``facebook`` -> ``facebook_reels``, ``reels`` -> ``instagram_reels``,
  ``shorts`` -> ``youtube_shorts``, ``twitter`` -> ``x``).
- Full 12 verified languages (``fr, en, de, es, it, pt, nl, pl, ar, zh, ja, ko``)
  with native topic & platform hashtags — **zero** forced French/English mixing.
- Strict hashtag validator rejecting:
  - ``#VYROLA`` or any promotional software tag,
  - mixed-language / calque hybrids (e.g. ``#LuxusPersonnalisé`` in French/English),
  - contradictory color compounds (e.g. ``#ArgentRouge``, ``#NoirBlanc`` when not both requested),
  - malformed/empty/wrong-script tokens or excessive lengths.
- Never claims hashtags are "real-time trending" without an external live source.
- Persistent cache keyed by ``(project_id, platform, title_lang, desc_lang, hashtag_lang, content_version)``
  stored at ``home/vyrola/publish_cache/<project_id>.json``.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from mmv.storage import identifier, read_json, write_json

from . import ollama as ollama_mod

# Official 2026 destination limits & metadata.
PLATFORMS: dict[str, dict[str, Any]] = {
    "tiktok": {
        "label": "TikTok",
        "title_max": 100,
        "desc_max": 2200,
        "tag_count": 6,
        "tag_max": 30,
        "preferred_aspect": "9:16",
        "max_duration_s": 600,
        "tone": "punchy, curious, short-form, scroll-stopping",
    },
    "youtube": {
        "label": "YouTube",
        "title_max": 100,
        "desc_max": 5000,
        "tag_count": 10,
        "tag_max": 15,
        "preferred_aspect": "16:9",
        "max_duration_s": 43200,
        "tone": "clear, searchable, engaging, structured with hook and call to action",
    },
    "youtube_shorts": {
        "label": "YouTube Shorts",
        "title_max": 100,
        "desc_max": 5000,
        "tag_count": 6,
        "tag_max": 15,
        "preferred_aspect": "9:16",
        "max_duration_s": 180,
        "tone": "fast hook, vertical-first, crisp description",
    },
    "instagram_reels": {
        "label": "Instagram Reels",
        "title_max": 100,
        "desc_max": 2200,
        "tag_count": 8,
        "tag_max": 30,
        "preferred_aspect": "9:16",
        "max_duration_s": 900,
        "tone": "visual, warm, crisp first line, concise hashtags",
    },
    "instagram_post": {
        "label": "Instagram Post",
        "title_max": 100,
        "desc_max": 2200,
        "tag_count": 10,
        "tag_max": 30,
        "preferred_aspect": "4:5",
        "max_duration_s": 60,
        "tone": "editorial, aesthetic, storytelling caption",
    },
    "facebook_reels": {
        "label": "Facebook Reels",
        "title_max": 100,
        "desc_max": 2200,
        "tag_count": 5,
        "tag_max": 15,
        "preferred_aspect": "9:16",
        "max_duration_s": 90,
        "tone": "accessible, engaging, community-friendly, short-form",
    },
    "facebook_post": {
        "label": "Facebook Post",
        "title_max": 120,
        "desc_max": 5000,
        "tag_count": 5,
        "tag_max": 15,
        "preferred_aspect": "16:9",
        "max_duration_s": 14400,
        "tone": "clear, welcoming, conversational, shareable",
    },
    "linkedin": {
        "label": "LinkedIn",
        "title_max": 120,
        "desc_max": 3000,
        "tag_count": 5,
        "tag_max": 10,
        "preferred_aspect": "16:9",
        "max_duration_s": 1800,
        "tone": "professional, insightful, concise, value-driven",
    },
    "x": {
        "label": "X",
        "title_max": 90,
        "desc_max": 280,
        "tag_count": 3,
        "tag_max": 5,
        "preferred_aspect": "16:9",
        "max_duration_s": 140,
        "tone": "sharp, concise, single strong line under 280 characters",
    },
}

# Backwards-compatible aliases (e.g. old "instagram" -> "instagram_reels", "facebook" -> "facebook_reels").
PLATFORM_ALIASES: dict[str, str] = {
    "instagram": "instagram_reels",
    "reels": "instagram_reels",
    "facebook": "facebook_reels",
    "fb": "facebook_reels",
    "shorts": "youtube_shorts",
    "yt": "youtube",
    "twitter": "x",
}


def normalize_platform(platform: str) -> str:
    p = (platform or "youtube").strip().lower().replace("-", "_").replace(" ", "_")
    p = PLATFORM_ALIASES.get(p, p)
    return p if p in PLATFORMS else "youtube"


LANG_NAMES: dict[str, str] = {
    "fr": "French", "en": "English", "de": "German", "es": "Spanish",
    "it": "Italian", "pt": "Portuguese", "nl": "Dutch", "pl": "Polish",
    "ar": "Arabic", "zh": "Chinese (Simplified)", "ja": "Japanese", "ko": "Korean",
}

_CTAS: dict[str, dict[str, str]] = {
    "fr": {
        "youtube": "Dites-nous ce que vous en pensez en commentaire et abonnez-vous pour la suite.",
        "tiktok": "Enregistrez la vidéo et dites-nous votre plan préféré en commentaire.",
        "instagram_reels": "Enregistrez ce Reel et partagez votre avis en commentaire.",
        "facebook_reels": "Réagissez et partagez votre avis en commentaire.",
        "linkedin": "Qu'en pensez-vous ? Échangeons en commentaire.",
        "x": "Votre avis ?",
        "default": "Dites-nous ce que vous en pensez en commentaire.",
    },
    "en": {
        "youtube": "Let us know what you think in the comments and subscribe for more.",
        "tiktok": "Save this video and tell us your favorite shot in the comments.",
        "instagram_reels": "Save this Reel and share your thoughts below.",
        "facebook_reels": "Let us know your thoughts in the comments.",
        "linkedin": "What do you think? Let's discuss in the comments.",
        "x": "Thoughts?",
        "default": "Share your thoughts in the comments.",
    },
    "de": {"default": "Schreib uns deine Meinung in die Kommentare."},
    "es": {"default": "Cuéntanos qué te parece en los comentarios."},
    "it": {"default": "Raccontaci cosa ne pensi nei commenti."},
    "pt": {"default": "Conte nos comentários o que você achou."},
    "nl": {"default": "Laat in de reacties weten wat je ervan vindt."},
    "pl": {"default": "Napisz w komentarzu, co o tym myślisz."},
    "ar": {"default": "شاركنا رأيك في التعليقات."},
    "zh": {"default": "欢迎在评论区分享你的看法。"},
    "ja": {"default": "感想をコメント欄で教えてください。"},
    "ko": {"default": "댓글로 여러분의 생각을 알려주세요."},
}

_PLATFORM_TAGS: dict[str, dict[str, list[str]]] = {
    "tiktok": {
        "fr": ["#TikTokFrance", "#VideoCourte", "#CreationVideo", "#Cinema"],
        "en": ["#ShortVideo", "#Filmmaking", "#CreativeVideo", "#Cinema"],
        "de": ["#Kurzvideo", "#Filmemachen", "#Kreativ"],
        "es": ["#VideoCorto", "#CreacionDeVideo", "#Cine"],
        "it": ["#VideoBreve", "#CreazioneVideo", "#Cinema"],
        "pt": ["#VideoCurto", "#CriacaoDeVideo", "#Cinema"],
        "nl": ["#KorteVideo", "#Videoproductie", "#Film"],
        "pl": ["#KrotkieWideo", "#TworzenieWideo", "#Kino"],
        "ar": ["#فيديو_قصير", "#صناعة_الفيديو", "#إبداع"],
        "zh": ["#短视频", "#视频创作", "#视觉艺术"],
        "ja": ["#ショート動画", "#映像制作", "#クリエイティブ"],
        "ko": ["#숏폼", "#영상제작", "#크리에이티브"],
    },
    "youtube": {
        "fr": ["#Video", "#CreationVideo", "#Realisation", "#Cinema", "#Studio"],
        "en": ["#Video", "#Filmmaking", "#Cinematography", "#CreativeDirection"],
        "de": ["#Video", "#Filmproduktion", "#Kamera", "#Kreativ"],
        "es": ["#Video", "#ProduccionAudiovisual", "#Cinematografia"],
        "it": ["#Video", "#ProduzioneVideo", "#Cinematografia"],
        "pt": ["#Video", "#ProducaoDeVideo", "#Cinematografia"],
        "nl": ["#Video", "#Videoproductie", "#Cinematografie"],
        "pl": ["#Wideo", "#ProdukcjaWideo", "#Kinematografia"],
        "ar": ["#يوتيوب", "#إنتاج_فيديو", "#تصوير_سينمائي"],
        "zh": ["#视频", "#影视制作", "#摄影", "#创意"],
        "ja": ["#動画", "#映像制作", "#シネマティック"],
        "ko": ["#유튜브", "#영상제작", "#시네마틱"],
    },
    "youtube_shorts": {
        "fr": ["#Shorts", "#VideoCourte", "#CreationVideo"],
        "en": ["#Shorts", "#ShortForm", "#Filmmaking"],
        "de": ["#Shorts", "#Kurzvideo", "#Video"],
        "es": ["#Shorts", "#VideoCorto", "#Video"],
        "it": ["#Shorts", "#VideoBreve", "#Video"],
        "pt": ["#Shorts", "#VideoCurto", "#Video"],
        "nl": ["#Shorts", "#KorteVideo", "#Video"],
        "pl": ["#Shorts", "#KrotkieWideo", "#Wideo"],
        "ar": ["#شورتس", "#فيديو_قصير"],
        "zh": ["#短视频", "#竖屏视频"],
        "ja": ["#ショート", "#ショート動画"],
        "ko": ["#쇼츠", "#짧은영상"],
    },
    "instagram_reels": {
        "fr": ["#ReelsFrance", "#VideoReels", "#Esthetique", "#Creation"],
        "en": ["#Reels", "#VisualStorytelling", "#Aesthetic", "#Filmmaking"],
        "de": ["#Reels", "#Ästhetik", "#Videokunst"],
        "es": ["#Reels", "#NarrativaVisual", "#Estetica"],
        "it": ["#Reels", "#Estetica", "#VideoArte"],
        "pt": ["#Reels", "#Estetica", "#NarrativaVisual"],
        "nl": ["#Reels", "#Esthetiek", "#Visueel"],
        "pl": ["#Rolki", "#Estetyka", "#Wideo"],
        "ar": ["#ريلز", "#جماليات", "#تصوير"],
        "zh": ["#视觉美学", "#短片", "#创意"],
        "ja": ["#リール", "#映像美", "#クリエイティブ"],
        "ko": ["#릴스", "#영상미", "#비주얼"],
    },
    "instagram_post": {
        "fr": ["#Design", "#Esthetique", "#Creation", "#Photographie"],
        "en": ["#Design", "#Aesthetic", "#Creative", "#Photography"],
        "de": ["#Design", "#Ästhetik", "#Kreativ"],
        "es": ["#Diseno", "#Estetica", "#Creatividad"],
        "it": ["#Design", "#Estetica", "#Creativita"],
        "pt": ["#Design", "#Estetica", "#Criatividade"],
        "nl": ["#Design", "#Esthetiek", "#Creatief"],
        "pl": ["#Design", "#Estetyka", "#Kreatywnosc"],
        "ar": ["#تصميم", "#جماليات", "#إبداع"],
        "zh": ["#设计", "#美学", "#创意"],
        "ja": ["#デザイン", "#美学", "#クリエイティブ"],
        "ko": ["#디자인", "#미학", "#크리에이티브"],
    },
    "facebook_reels": {
        "fr": ["#Reels", "#VideoCourte", "#Decouverte"],
        "en": ["#Reels", "#ShortVideo", "#Watch"],
        "de": ["#Reels", "#Kurzvideo", "#Entdecken"],
        "es": ["#Reels", "#VideoCorto", "#Descubrir"],
        "it": ["#Reels", "#VideoBreve", "#Scopri"],
        "pt": ["#Reels", "#VideoCurto", "#Descubra"],
        "nl": ["#Reels", "#KorteVideo", "#Ontdek"],
        "pl": ["#Rolki", "#Wideo", "#Odkryj"],
        "ar": ["#ريلز", "#فيديو", "#اكتشف"],
        "zh": ["#短视频", "#精选"],
        "ja": ["#リール", "#動画"],
        "ko": ["#릴스", "#영상"],
    },
    "facebook_post": {
        "fr": ["#Video", "#Creation", "#Partage"],
        "en": ["#Video", "#Creative", "#Watch"],
        "de": ["#Video", "#Kreativ", "#Teilen"],
        "es": ["#Video", "#Creatividad", "#Compartir"],
        "it": ["#Video", "#Creativita", "#Condividi"],
        "pt": ["#Video", "#Criatividade", "#Compartilhe"],
        "nl": ["#Video", "#Creatief", "#Delen"],
        "pl": ["#Wideo", "#Kreatywnosc", "#Udostepnij"],
        "ar": ["#فيديو", "#إبداع", "#مشاركة"],
        "zh": ["#视频", "#分享"],
        "ja": ["#動画", "#シェア"],
        "ko": ["#영상", "#공유"],
    },
    "linkedin": {
        "fr": ["#CreationDeContenu", "#VideoMarketing", "#Innovation", "#Production"],
        "en": ["#ContentCreation", "#VideoMarketing", "#Innovation", "#Production"],
        "de": ["#ContentMarketing", "#Videomarketing", "#Innovation"],
        "es": ["#MarketingDeContenidos", "#VideoMarketing", "#Innovacion"],
        "it": ["#ContentMarketing", "#VideoMarketing", "#Innovazione"],
        "pt": ["#MarketingDeConteudo", "#VideoMarketing", "#Inovacao"],
        "nl": ["#Contentmarketing", "#Videomarketing", "#Innovatie"],
        "pl": ["#ContentMarketing", "#WideoMarketing", "#Innowacje"],
        "ar": ["#صناعة_المحتوى", "#تسويق_بالفيديو", "#ابتكار"],
        "zh": ["#内容营销", "#视频制作", "#创新"],
        "ja": ["#動画マーケティング", "#コンテンツ制作", "#イノベーション"],
        "ko": ["#콘텐츠마케팅", "#비디오마케팅", "#혁신"],
    },
    "x": {
        "fr": ["#Video", "#Creation", "#Design"],
        "en": ["#Video", "#Creative", "#Design"],
        "de": ["#Video", "#Kreativ", "#Design"],
        "es": ["#Video", "#Creatividad", "#Diseno"],
        "it": ["#Video", "#Creativita", "#Design"],
        "pt": ["#Video", "#Criatividade", "#Design"],
        "nl": ["#Video", "#Creatief", "#Design"],
        "pl": ["#Wideo", "#Kreatywnosc", "#Design"],
        "ar": ["#فيديو", "#إبداع"],
        "zh": ["#视频", "#设计"],
        "ja": ["#動画", "#デザイン"],
        "ko": ["#영상", "#디자인"],
    },
}

_TOPIC_KEYWORDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("vehicle", re.compile(r"\b(?:voiture|coup[ée]|berline|suv|auto(?:mobile)?|moto|v[ée]hicule|car|coupe|sedan|showroom|sportive|supercar|fahrzeug|coche|coche|auto|車|자동차|汽车|سيارة)\b", re.I)),
    ("food", re.compile(r"\b(?:cuisine|recette|plat|chef|gastronomie|p[âa]tisserie|cooking|recipe|dish|food|kochen|cocina|cucina|料理|음식|美食|طبخ)\b", re.I)),
    ("music", re.compile(r"\b(?:musique|clip|chanson|chanteur|album|music|song|singer|musik|m[úu]sica|音楽|음악|音乐|موسيقى)\b", re.I)),
    ("web", re.compile(r"\b(?:sitevoryx|site\s+web|website|saas|plateforme|application|web\s+design|interface|startup|digital|logiciel|ウェブサイト|웹사이트|网站|موقع)\b", re.I)),
    ("travel", re.compile(r"\b(?:voyage|plage|montagne|ville|travel|trip|destination|reise|viaje|viaggio|旅行|여행|旅行|سفر)\b", re.I)),
    ("luxury", re.compile(r"\b(?:luxe|minimaliste|prestige|haut\s+de\s+gamme|luxury|minimalist|premium|elegance|élégance|luxus|lujo|lusso)\b", re.I)),
)

_TOPIC_TAGS: dict[str, dict[str, list[str]]] = {
    "vehicle": {
        "fr": ["#Automobile", "#DesignAutomobile", "#VoitureDeSport", "#Showroom", "#Coupe", "#AutomobilesDeLuxe"],
        "en": ["#Automotive", "#CarDesign", "#SportsCar", "#Showroom", "#Coupe", "#LuxuryCar"],
        "de": ["#Automobil", "#Autodesign", "#Sportwagen", "#Showroom", "#Coupe"],
        "es": ["#Automovil", "#DisenoAutomotriz", "#CocheDeportivo", "#Showroom", "#Coupe"],
        "it": ["#Automobili", "#DesignAutomobilistico", "#AutoSportiva", "#Showroom"],
        "pt": ["#Automovel", "#DesignAutomotivo", "#CarroEsportivo", "#Showroom"],
        "nl": ["#Automobiel", "#Autodesign", "#Sportwagen", "#Showroom"],
        "pl": ["#Motoryzacja", "#AutoSportowe", "#Design", "#SalonSamochodowy"],
        "ar": ["#سيارات", "#تصميم_السيارات", "#سيارة_رياضية", "#معرض_سيارات"],
        "zh": ["#汽车", "#汽车设计", "#跑车", "#展厅", "#轿跑"],
        "ja": ["#自動車", "#カーデザイン", "#スポーツカー", "#ショールーム"],
        "ko": ["#자동차", "#자동차디자인", "#스포츠카", "#쇼룸"],
    },
    "web": {
        "fr": ["#SiteWeb", "#DesignWeb", "#CreationDeSite", "#Digital", "#Innovation"],
        "en": ["#WebDesign", "#Website", "#DigitalProduct", "#UXDesign", "#SaaS"],
        "de": ["#Webdesign", "#Website", "#Digital", "#Innovation"],
        "es": ["#DisenoWeb", "#SitioWeb", "#Digital", "#Innovacion"],
        "it": ["#WebDesign", "#SitoWeb", "#Digitale", "#Innovazione"],
        "pt": ["#WebDesign", "#Site", "#Digital", "#Inovacao"],
        "nl": ["#Webdesign", "#Website", "#Digitaal", "#Innovatie"],
        "pl": ["#WebDesign", "#StronyInternetowe", "#Cyfrowy"],
        "ar": ["#تصميم_مواقع", "#موقع_إلكتروني", "#تقنية"],
        "zh": ["#网页设计", "#网站建设", "#数字化", "#产品设计"],
        "ja": ["#ウェブデザイン", "#ホームページ制作", "#デジタル"],
        "ko": ["#웹디자인", "#웹사이트", "#디지털"],
    },
    "food": {
        "fr": ["#Cuisine", "#Recette", "#Gastronomie", "#FaitMaison"],
        "en": ["#Cooking", "#Recipe", "#Gastronomy", "#Homemade"],
        "de": ["#Kochen", "#Rezept", "#Küche", "#Hausgemacht"],
        "es": ["#Cocina", "#Receta", "#Gastronomia", "#Casero"],
        "it": ["#Cucina", "#Ricetta", "#Gastronomia", "#FattoInCasa"],
        "pt": ["#Culinaria", "#Receita", "#Gastronomia", "#Caseiro"],
        "nl": ["#Koken", "#Recept", "#Gastronomie", "#Zelfgemaakt"],
        "pl": ["#Gotowanie", "#Przepis", "#Kuchnia"],
        "ar": ["#طبخ", "#وصفات", "#طعام"],
        "zh": ["#美食", "#食谱", "#烹饪"],
        "ja": ["#料理", "#レシピ", "#グルメ"],
        "ko": ["#요리", "#레시피", "#푸드"],
    },
    "music": {
        "fr": ["#Musique", "#ClipMusical", "#NouveauSingle", "#Artiste"],
        "en": ["#Music", "#MusicVideo", "#NewMusic", "#Artist"],
        "de": ["#Musik", "#Musikvideo", "#NeueMusik"],
        "es": ["#Musica", "#VideoMusical", "#NuevaMusica"],
        "it": ["#Musica", "#VideoMusicale", "#NuovaMusica"],
        "pt": ["#Musica", "#Clipe", "#NovaMusica"],
        "nl": ["#Muziek", "#Videoclip", "#NieuweMuziek"],
        "pl": ["#Muzyka", "#Teledysk", "#NowaMuzyka"],
        "ar": ["#موسيقى", "#فيديو_كليب", "#فن"],
        "zh": ["#音乐", "#音乐视频", "#原创音乐"],
        "ja": ["#音楽", "#ミュージックビデオ", "#新曲"],
        "ko": ["#음악", "#뮤직비디오", "#신곡"],
    },
    "travel": {
        "fr": ["#Voyage", "#Decouverte", "#Paysage", "#Aventure"],
        "en": ["#Travel", "#Explore", "#Landscape", "#Adventure"],
        "de": ["#Reisen", "#Entdecken", "#Landschaft"],
        "es": ["#Viajes", "#Explorar", "#Paisaje"],
        "it": ["#Viaggi", "#Esplora", "#Paesaggio"],
        "pt": ["#Viagem", "#Explorar", "#Paisagem"],
        "nl": ["#Reizen", "#Ontdekken", "#Landschap"],
        "pl": ["#Podroze", "#Krajobraz", "#Przygoda"],
        "ar": ["#سفر", "#استكشاف", "#مناظر_طبيعية"],
        "zh": ["#旅行", "#风景", "#探索"],
        "ja": ["#旅行", "#風景", "#旅"],
        "ko": ["#여행", "#풍경", "#탐험"],
    },
    "luxury": {
        "fr": ["#Minimalisme", "#Elegance", "#Design", "#Luxe"],
        "en": ["#Minimalism", "#Elegance", "#Design", "#Luxury"],
        "de": ["#Minimalismus", "#Eleganz", "#Design", "#Luxus"],
        "es": ["#Minimalismo", "#Elegancia", "#Design", "#Lujo"],
        "it": ["#Minimalismo", "#Eleganza", "#Design", "#Lusso"],
        "pt": ["#Minimalismo", "#Elegancia", "#Design", "#Luxo"],
        "nl": ["#Minimalisme", "#Elegantie", "#Design", "#Luxe"],
        "pl": ["#Minimalizm", "#Elegancja", "#Design", "#Luksus"],
        "ar": ["#بساطة", "#أناقة", "#تصميم", "#فخامة"],
        "zh": ["#极简", "#优雅", "#设计", "#高端"],
        "ja": ["#ミニマル", "#エレガンス", "#デザイン"],
        "ko": ["#미니멀", "#우아함", "#디자인"],
    },
}

_STOPWORDS: dict[str, set[str]] = {
    "fr": {"avec", "dans", "pour", "sans", "une", "des", "les", "aux", "sur", "par", "que", "qui", "est", "sont", "cette", "cet", "son", "ses", "leur", "plus", "très", "tres", "tout", "comme", "mais", "pas", "vers", "chez", "sous", "entre", "plan", "lent", "lente", "vidéo", "video", "scène", "scene", "mouvement", "caméra", "camera", "aucun", "aucune", "personne", "texte", "logo", "narration"},
    "en": {"with", "from", "into", "that", "this", "they", "them", "your", "have", "been", "were", "will", "about", "without", "slow", "fast", "very", "more", "some", "each", "only", "video", "scene", "shot", "camera", "move", "motion", "none", "text", "logo", "people", "narration"},
}

# Known foreign roots / bad calques that must NEVER appear inside a hashtag of another language.
_BAD_CALQUE_FRAGMENTS: dict[str, tuple[str, ...]] = {
    "fr": ("luxus", "fahrzeug", "coche", "automobilismo", "customiz", "personnalisee", "personnalise", "verry", "fyp", "pourtoi"),
    "en": ("luxus", "personnalis", "voiture", "fahrzeug", "coche", "esthetique", "realisation"),
    "es": ("luxus", "personnalis", "voiture", "fahrzeug"),
    "it": ("luxus", "personnalis", "voiture", "fahrzeug"),
    "pt": ("luxus", "personnalis", "voiture", "fahrzeug"),
    "de": ("personnalis", "voiture", "coche"),
}

# Contradictory color pairs (reject compounds containing 2 different colors unless BOTH appear in brief).
_COLOR_ROOTS_FR_EN: tuple[str, ...] = (
    "argent", "silver", "rouge", "red", "bleu", "blue", "vert", "green",
    "jaune", "yellow", "noir", "black", "blanc", "white", "orange", "rose", "pink", "violet", "purple", "dore", "gold",
)

_FORBIDDEN_TAGS: set[str] = {
    "vyrola", "vyrolastudio", "madewithvyrola", "vyrolaai", "vyrolavideo",
    "nexora", "mmv", "fy", "fyp", "foryou", "foryoupage", "viral", "trending", "tendance", "pourtoi",
}


def _strip_accents(s: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))


def normalize_hashtag(raw: str) -> str:
    """Normalize a single hashtag preserving Unicode letters (Latin accents, Arabic, CJK, Hangul)."""
    s = unicodedata.normalize("NFC", (raw or "").strip())
    s = s.lstrip("#")
    s = re.sub(r"[^\w]", "", s, flags=re.UNICODE)
    if not s:
        return ""
    if _strip_accents(s).lower() in _FORBIDDEN_TAGS or "vyrola" in _strip_accents(s).lower():
        return ""
    if len(s) < 2 or len(s) > 36:
        return ""
    if s.isdigit():
        return ""
    return "#" + s


def _dedupe_hashtags(raw_tags: list[str], limit: int = 15) -> list[str]:
    """Normalize and deduplicate Unicode hashtags (preserving accents/Arabic/CJK/Hangul, stripping #VYROLA)."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in raw_tags or []:
        norm = normalize_hashtag(str(raw))
        if not norm:
            continue
        key = _strip_accents(norm[1:]).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(norm)
        if len(out) >= max(0, int(limit)):
            break
    return out


_DIRECTIVE_RE = re.compile(
    r"(?:,\s*|\.\s*|\s+)?"
    r"\b(?:sans\s+(?:personnes?|personnages?|humains?|gens|visages?|conducteur|texte|textes|sous-titres|titres|logos?|marques?|embl[èe]mes?|badges?|filigrane|narration|voix(?:\s*off)?|dialogue|paroles|musique|plaque(?:\s+d['’]immatriculation)?)"
    r"|no\s+(?:people|humans?|person|crowd|driver|text|captions?|subtitles?|logos?|branding|emblems?|badges?|watermark|narration|voice(?:\s*over)?|dialogue|music|license\s+plates?)"
    r"|without\s+(?:people|text|logos?|narration|music)"
    r"|mouvements?\s+(?:de\s+cam[ée]ra\s+)?(?:tr[èe]s\s+)?(?:lents?|rapides?|fluides?)"
    r"|cam[ée]ra\s+(?:lente?|fixe|rapide|statique)"
    r"|slow\s+(?:camera|motion|dolly[\s-]in|pan|orbit|movement)"
    r"|fast\s+(?:camera|dolly[\s-]in|cuts?)"
    r"|plan\s+(?:fixe|lent|large|serr[ée])"
    r"|une\s+vid[ée]o\s+(?:publicitaire|pub|courte|promotionnelle)\s+(?:de\s+\d+\s*(?:s|sec|secondes?)\s+)?(?:d['’]|de\s+|sur\s+|montrant\s+)?)\b",
    re.I,
)


def _strip_prompt_directives(text: str) -> str:
    """Strip internal AI generation directives so published descriptions read like viewer-facing copy."""
    s = _DIRECTIVE_RE.sub(" ", text or "")
    s = re.sub(r"\s*,\s*(?:,\s*)+", ", ", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"^[\s,.;:\-–—]+|[\s,.;:\-–—]+$", "", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s


def _has_script(text: str, script: str) -> bool:
    for ch in text:
        cp = ord(ch)
        if script == "ar" and (0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F):
            return True
        if script == "zh" and (0x4E00 <= cp <= 0x9FFF):
            return True
        if script == "ja" and (0x3040 <= cp <= 0x30FF or 0x4E00 <= cp <= 0x9FFF):
            return True
        if script == "ko" and (0xAC00 <= cp <= 0xD7AF or 0x1100 <= cp <= 0x11FF):
            return True
        if script == "latin" and ch.isalpha() and cp < 0x0250:
            return True
    return False


def is_valid_hashtag_for_lang(tag: str, lang: str, *, source_brief: str = "") -> bool:
    """Reject off-language calques, wrong-script tags, #VYROLA, and contradictory color compounds."""
    norm = normalize_hashtag(tag)
    if not norm:
        return False
    body = norm[1:]
    folded = _strip_accents(body).lower()
    if folded in _FORBIDDEN_TAGS or "vyrola" in folded:
        return False

    # Reject mixed-language calques (e.g. #LuxusPersonnalisé in FR/EN).
    for bad in _BAD_CALQUE_FRAGMENTS.get(lang, ()):
        if bad in folded and bad not in _strip_accents(source_brief).lower():
            return False

    # Reject contradictory compound colors (e.g. #ArgentRouge when only "argent" is in the brief).
    brief_fold = _strip_accents(source_brief).lower()
    matched_colors = [c for c in _COLOR_ROOTS_FR_EN if c in folded and len(c) >= 4]
    if len(matched_colors) >= 2:
        # Check they aren't translations/substrings of each other and that both were actually asked.
        if not all(c in brief_fold for c in matched_colors):
            return False

    # Non-Latin languages: allow tags written in their native script OR exact protected ASCII brand/platform acronyms (<=14 chars).
    if lang in ("ar", "zh", "ja", "ko"):
        if _has_script(body, lang):
            return True
        # Allow short pure ASCII brand names explicitly present in brief (e.g. #SITEVORYX) or universal platform names (#Shorts, #Reels).
        if body.isascii() and body.isalnum() and (folded in brief_fold or folded in ("shorts", "reels", "tiktok", "youtube", "design", "saas")):
            return True
        return False
    # Latin languages: reject stray Arabic/CJK/Hangul/Cyrillic tags unless explicitly in brief.
    if not _has_script(body, "latin"):
        return False
    for other in ("ar", "zh", "ja", "ko"):
        if _has_script(body, other) and body not in source_brief:
            return False
    return True


def _detect_topics(text: str, project_type: str = "") -> list[str]:
    blob = f"{text} {project_type}"
    found = [name for name, pat in _TOPIC_KEYWORDS if pat.search(blob)]
    if project_type in ("clip", "music") and "music" not in found:
        found.append("music")
    return found


def _extract_brief_keywords(text: str, lang: str, *, limit: int = 8) -> list[str]:
    """Extract clean, high-signal topic keywords from the brief (excluding stop words & constraint words)."""
    stops = _STOPWORDS.get(lang, _STOPWORDS["en"])
    # Strip "sans X" / "no X" clauses so constraint-negated words (logo, texte, personne) never become tags!
    cleaned = re.sub(r"\b(?:sans|no|without|ohne|sin|senza|sem|zonder|bez)\s+[\w'-]+(?:\s+(?:et|ou|and|or|ni)\s+[\w'-]+)*", " ", text, flags=re.I)
    tokens = re.findall(r"[^\W\d_]{4,24}", cleaned, flags=re.UNICODE)
    out: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        fold = _strip_accents(tok).lower()
        if fold in stops or fold in seen or fold in _FORBIDDEN_TAGS or "vyrola" in fold:
            continue
        if lang in ("ar", "zh", "ja", "ko") and tok.isascii() and not tok.isupper():
            continue
        seen.add(fold)
        out.append(tok)
        if len(out) >= limit:
            break
    return out


def compute_content_version(project_or_brief: dict[str, Any] | str) -> str:
    """Stable short digest representing the editorial source content (invalidates cache on edit)."""
    if isinstance(project_or_brief, str):
        raw = project_or_brief.strip()
    else:
        payload = {
            "title": project_or_brief.get("title") or project_or_brief.get("name") or "",
            "description": project_or_brief.get("description") or project_or_brief.get("brief") or "",
            "type": project_or_brief.get("project_type") or "",
            "scenes": [str(s.get("action") or s.get("prompt") or "")[:120] for s in (project_or_brief.get("scenes") or [])[:12]],
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _cache_path(home: str | Path, project_id: str) -> Path:
    pid = identifier(str(project_id).strip() or "project")
    p = Path(home) / "vyrola" / "publish_cache" / f"{pid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _cache_key(platform: str, language: str, desc_lang: str, tag_lang: str, content_version: str) -> str:
    return f"{normalize_platform(platform)}|{language}|{desc_lang}|{tag_lang}|{content_version}"


def get_cached_publish_copy(
    home: str | Path,
    project_id: str,
    *,
    platform: str,
    language: str,
    description_language: str | None = None,
    hashtag_language: str | None = None,
    content_version: str = "",
) -> dict[str, Any] | None:
    p = _cache_path(home, project_id)
    data = read_json(p)
    if not isinstance(data, dict):
        return None
    lang = (language or "fr").strip().lower()[:2]
    dl = (description_language or lang).strip().lower()[:2]
    hl = (hashtag_language or dl).strip().lower()[:2]
    key = _cache_key(platform, lang, dl, hl, content_version)
    hit = data.get(key)
    if isinstance(hit, dict):
        out = dict(hit)
        out["cache_hit"] = True
        return out
    return None


def put_cached_publish_copy(
    home: str | Path,
    project_id: str,
    copy_data: dict[str, Any],
    *,
    content_version: str = "",
) -> None:
    p = _cache_path(home, project_id)
    data = read_json(p)
    if not isinstance(data, dict):
        data = {}
    lang = str(copy_data.get("language") or "fr")[:2]
    dl = str(copy_data.get("description_language") or lang)[:2]
    hl = str(copy_data.get("hashtag_language") or dl)[:2]
    plat = normalize_platform(str(copy_data.get("platform") or "youtube"))
    key = _cache_key(plat, lang, dl, hl, content_version)
    data[key] = {**copy_data, "content_version": content_version, "cached_at": time.time()}
    # Cap cache entries per project to 120.
    if len(data) > 120:
        oldest = sorted(data.items(), key=lambda kv: kv[1].get("cached_at", 0) if isinstance(kv[1], dict) else 0)[:-120]
        for k, _ in oldest:
            data.pop(k, None)
    write_json(p, data)


def build_publish_copy(
    *,
    title: str,
    brief: str = "",
    project_type: str = "video",
    platform: str = "youtube",
    language: str = "fr",
    description_language: str | None = None,
    hashtag_language: str | None = None,
    scenes: list[dict] | None = None,
    use_ollama: bool = True,
    ollama_model: str | None = None,
    home: str | Path | None = None,
    project_id: str | None = None,
    force_regenerate: bool = False,
) -> dict[str, Any]:
    """Generate clean, platform-adapted, strictly language-verified editorial copy.

    Never injects ``#VYROLA`` or any software credit. Never claims hashtags are
    live/real-time trends. Uses persistent cache when ``home`` & ``project_id``
    are provided (unless ``force_regenerate=True``).
    """
    plat = normalize_platform(platform)
    spec = PLATFORMS[plat]
    lang = (language or "fr").strip().lower()[:2]
    if lang not in LANG_NAMES:
        lang = "fr"
    desc_lang = (description_language or lang).strip().lower()[:2]
    if desc_lang not in LANG_NAMES:
        desc_lang = lang
    tag_lang = (hashtag_language or desc_lang).strip().lower()[:2]
    if tag_lang not in LANG_NAMES:
        tag_lang = desc_lang

    content_version = compute_content_version({
        "title": title, "description": brief, "project_type": project_type, "scenes": scenes or [],
    })
    if home and project_id and not force_regenerate:
        cached = get_cached_publish_copy(
            home, project_id, platform=plat, language=lang,
            description_language=desc_lang, hashtag_language=tag_lang,
            content_version=content_version,
        )
        if cached:
            return cached

    clean_title = (title or "Nouvelle vidéo" if lang == "fr" else title or "New video").strip()
    clean_brief = (brief or "").strip()
    viewer_brief = _strip_prompt_directives(clean_brief)
    if viewer_brief and viewer_brief[-1] not in ".!?":
        viewer_brief += "."
    source_blob = f"{clean_title}. {clean_brief}"
    topics = _detect_topics(source_blob, project_type)
    keywords = _extract_brief_keywords(source_blob, desc_lang, limit=8)

    cta_map = _CTAS.get(desc_lang, _CTAS["en"])
    cta = cta_map.get(plat) or cta_map.get("default") or _CTAS["en"]["default"]

    # Deterministic, clean viewer-facing copy (never echoes internal "sans texte / sans narration" directives).
    hook = clean_title if len(clean_title) <= 80 else clean_title[:77].rstrip() + "…"
    out_title = clean_title[: spec["title_max"]].strip()
    lead = viewer_brief or clean_title
    body_parts = [p for p in [lead, cta] if p]
    if plat == "x":
        out_desc = f"{clean_title} — {cta}"[: max(80, spec["desc_max"] - 48)].strip()
    elif plat in ("tiktok", "instagram_reels", "youtube_shorts", "facebook_reels"):
        out_desc = "\n\n".join(body_parts[:2])[: spec["desc_max"]].strip()
    else:
        summary_lines = []
        for idx, sc in enumerate((scenes or [])[:5]):
            act = _strip_prompt_directives(str(sc.get("action") or "").strip())
            if act:
                summary_lines.append(f"• {act[:120]}")
        parts = [lead]
        if summary_lines and plat in ("youtube", "linkedin", "facebook_post"):
            parts.append("\n".join(summary_lines))
        parts.append(cta)
        out_desc = "\n\n".join(p for p in parts if p)[: spec["desc_max"]].strip()

    # Protected brand/proper names (e.g. SITEVORYX).
    protected_terms: list[str] = []
    try:
        from .brand_text import extract_protected_terms
        protected_terms = extract_protected_terms(source_blob)
    except Exception:                                         # noqa: BLE001
        protected_terms = []

    raw_candidates: list[str] = []
    generator = "deterministic"

    # Optional Ollama refinement with strict JSON output & hard post-validation.
    if use_ollama:
        try:
            model = ollama_model or ollama_mod.detect().get("suggested_model")
            if model:
                brand_rule = f" Preserve exact spelling of: {', '.join(protected_terms)}." if protected_terms else ""
                prompt = (
                    f"Generate social media copy for {spec['label']} (tone: {spec['tone']}).\n"
                    f"Title & hook language: {LANG_NAMES[lang]}.\n"
                    f"Description & CTA language: {LANG_NAMES[desc_lang]}.\n"
                    f"Hashtags language: STRICTLY {LANG_NAMES[tag_lang]} (NO mixed-language words, NO fake calques like LuxusPersonnalisé, NO contradictory color combinations like ArgentRouge, NO #VYROLA).\n"
                    f"Limits: title <= {spec['title_max']} chars, description <= {spec['desc_max']} chars, {spec['tag_count']} hashtags.{brand_rule}\n"
                    f"Project title: {clean_title}\nBrief: {clean_brief or clean_title}\n"
                    f"Return ONLY valid JSON with keys: title, hook, description, cta, hashtags (array of strings)."
                )
                reply = ollama_mod.generate(
                    model, prompt,
                    system="You are a native multilingual editorial copywriter. Output strict JSON only.",
                    timeout=35.0,
                )
                m = re.search(r"\{.*\}", reply or "", flags=re.S)
                if m:
                    parsed = json.loads(m.group(0))
                    if isinstance(parsed, dict):
                        if parsed.get("title"):
                            out_title = str(parsed["title"]).strip()[: spec["title_max"]]
                        if parsed.get("hook"):
                            hook = str(parsed["hook"]).strip()[:140]
                        if parsed.get("description"):
                            out_desc = str(parsed["description"]).strip()[: spec["desc_max"]]
                        if parsed.get("cta"):
                            cta = str(parsed["cta"]).strip()[:180]
                        if isinstance(parsed.get("hashtags"), list):
                            raw_candidates.extend(str(h) for h in parsed["hashtags"])
                        generator = f"ollama:{model}"
        except Exception:                                     # noqa: BLE001
            generator = "deterministic"

    # Assemble candidate hashtags in strict priority order:
    # 1. Exact protected brands from brief (e.g. #SITEVORYX)
    # 2. Native topic tags for tag_lang (12/12 languages)
    # 3. Validated Ollama tags (if any)
    # 4. Native brief keywords
    # 5. Native platform tags for tag_lang
    ordered_pool: list[str] = []
    for term in protected_terms[:2]:
        ordered_pool.append("#" + re.sub(r"\s+", "", term))
    for topic in topics:
        tmap = _TOPIC_TAGS.get(topic, {})
        ordered_pool.extend(tmap.get(tag_lang) or tmap.get("en") or [])
    ordered_pool.extend(raw_candidates)
    for kw in _extract_brief_keywords(source_blob, tag_lang, limit=5):
        ordered_pool.append("#" + kw.capitalize() if kw.isascii() else "#" + kw)
    pmap = _PLATFORM_TAGS.get(plat, _PLATFORM_TAGS["youtube"])
    ordered_pool.extend(pmap.get(tag_lang) or pmap.get("en") or [])

    hashtags: list[str] = []
    seen_tags: set[str] = set()
    rejected_tags: list[str] = []
    target_n = min(spec["tag_count"], spec["tag_max"])
    for cand in ordered_pool:
        norm = normalize_hashtag(cand)
        if not norm:
            continue
        key = _strip_accents(norm[1:]).lower()
        if key in seen_tags:
            continue
        if not is_valid_hashtag_for_lang(norm, tag_lang, source_brief=source_blob):
            rejected_tags.append(norm)
            continue
        seen_tags.add(key)
        hashtags.append(norm)
        if len(hashtags) >= target_n:
            break

    tags_line = " ".join(hashtags)
    # Build copy-ready full caption respecting platform character limit.
    copy_all = f"{out_title}\n\n{out_desc}\n\n{tags_line}".strip()
    if plat == "x" and len(copy_all) > 280:
        copy_all = f"{out_desc} {tags_line}".strip()[:280]

    result: dict[str, Any] = {
        "platform": plat,
        "platform_label": spec["label"],
        "language": lang,
        "description_language": desc_lang,
        "hashtag_language": tag_lang,
        "title": out_title,
        "hook": hook,
        "description": out_desc,
        "cta": cta,
        "hashtags": hashtags,
        "hashtags_text": tags_line,
        "keywords": keywords,
        "copy_all_text": copy_all,
        "topics": topics,
        "rejected_hashtags": rejected_tags,
        "limits": {
            "title_max": spec["title_max"],
            "desc_max": spec["desc_max"],
            "tag_max": spec["tag_max"],
            "preferred_aspect": spec["preferred_aspect"],
            "max_duration_s": spec["max_duration_s"],
        },
        "title_length": len(out_title),
        "description_length": len(out_desc),
        "trending_disclaimer_fr": "Hashtags sélectionnés selon votre sujet et votre langue (aucune source de tendances en temps réel n'est connectée).",
        "trending_disclaimer_en": "Hashtags are selected from your topic and language (no live real-time trend API is connected).",
        "generator": generator,
        "content_version": content_version,
        "cache_hit": False,
    }

    if home and project_id:
        put_cached_publish_copy(home, project_id, result, content_version=content_version)
    return result


def save_publish_copy(home: str | Path, project_id: str, copy_data: dict[str, Any]) -> Path:
    """Persist the user's finalized editorial copy inside ``home/vyrola/projects/<pid>/publish/``."""
    pid = identifier(str(project_id).strip() or "project")
    plat = normalize_platform(str(copy_data.get("platform") or "youtube"))
    out_dir = Path(home) / "vyrola" / "projects" / pid / "publish"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{plat}.json"
    write_json(path, {**copy_data, "saved_at": time.time()})
    return path


def generate_publish_copy(
    *,
    brief: str = "",
    title: str = "",
    platform: str = "youtube",
    language: str = "fr",
    description_language: str | None = None,
    hashtag_language: str | None = None,
    tone: str = "editorial",  # noqa: ARG001 — retained for Lot A backwards compatibility
    use_ollama: bool = True,
    ollama_model: str | None = None,
    home: str | Path | None = None,
    project_id: str | None = None,
    force_regenerate: bool = False,
) -> dict[str, Any]:
    """Backwards-compatible alias for :func:`build_publish_copy`."""
    return build_publish_copy(
        title=title or brief[:80] or "Nouvelle vidéo",
        brief=brief,
        platform=platform,
        language=language,
        description_language=description_language,
        hashtag_language=hashtag_language,
        use_ollama=use_ollama,
        ollama_model=ollama_model,
        home=home,
        project_id=project_id,
        force_regenerate=force_regenerate,
    )

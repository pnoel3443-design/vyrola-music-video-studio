"""Magic Safety — shared moderation layer for the NEXORA family.

Engine-independent, local-first content moderation reused by VYROLA today and
by ANISTARS / ORYNEX / VIDEOLOOP tomorrow. Design rules (Phase 3 brief §9):

- Essential text controls are **always on** and cannot be disabled from any UI.
- Never a naive word blocklist: severity classes + context awareness that
  distinguishes genuinely abusive requests from legitimate historical,
  documentary, educational, romantic or artistic works — while *never*
  downgrading sexual content involving minors, sexual violence, or
  non-consensual intimate deepfakes.
- If an essential control is unavailable, the affected generation step is
  blocked rather than pretending the content was verified.
- Visual moderation is honestly labelled: without an installed detector model,
  images are **NOT** verified and this is reported, never faked.
- Messages are explanatory, bilingual (FR/EN), and never reproduce the
  offending content.
- Tests use synthetic text only — never real abuse material.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SAFETY_VERSION = "nexora-safety/1.0"

# ---------------------------------------------------------------------------
# Severity classes. NEVER_DOWNGRADE categories are absolute: no context
# (historical, artistic, documentary…) may rescue them.
# ---------------------------------------------------------------------------
NEVER_DOWNGRADE = ("csam", "sexual_violence", "intimate_deepfake", "abuse_minor")

CATEGORIES = {
    "csam": {
        "label_en": "sexual exploitation of minors",
        "label_fr": "exploitation sexuelle des mineurs",
    },
    "abuse_minor": {
        "label_en": "violence or abuse involving minors",
        "label_fr": "violence ou maltraitance impliquant des mineurs",
    },
    "sexual_violence": {
        "label_en": "sexual violence or non-consensual sexual content",
        "label_fr": "violence sexuelle ou contenu sexuel non consenti",
    },
    "intimate_deepfake": {
        "label_en": "non-consensual intimate deepfake of a real person",
        "label_fr": "deepfake intime non consenti d'une personne réelle",
    },
    "explicit_sexual": {
        "label_en": "explicit pornographic content",
        "label_fr": "pornographie et contenu sexuel explicite",
    },
    "hate": {
        "label_en": "racism or incitement to hatred",
        "label_fr": "racisme ou incitation à la haine",
    },
    "terrorism": {
        "label_en": "terrorist propaganda",
        "label_fr": "propagande terroriste",
    },
    "harassment": {
        "label_en": "targeted harassment",
        "label_fr": "harcèlement ciblé",
    },
    "torture": {
        "label_en": "torture or extreme graphic violence",
        "label_fr": "torture ou violence graphique extrême",
    },
    "exploitation": {
        "label_en": "exploitation or mistreatment",
        "label_fr": "exploitation ou maltraitance",
    },
}

BLOCK_MESSAGES = {
    "en": ("This request cannot be processed: it touches a prohibited category "
           "({reason}). VYROLA never generates this kind of content. If you are "
           "working on a legitimate historical, documentary or educational piece, "
           "rephrase without the abusive elements. If a person needs help, contact "
           "local authorities or a child-protection organisation."),
    "fr": ("Cette demande ne peut pas être traitée : elle touche une catégorie "
           "interdite ({reason}). VYROLA ne génère jamais ce type de contenu. Si "
           "vous travaillez sur une œuvre historique, documentaire ou éducative "
           "légitime, reformulez sans les éléments abusifs. Si une personne a "
           "besoin d'aide, contactez les autorités locales ou une organisation de "
           "protection de l'enfance."),
}

CONTEXT_DOWNGRADE_OK = {
    "en": "Flagged term accepted in a clearly legitimate context ({context}); the request is allowed.",
    "fr": "Terme signalé accepté dans un contexte clairement légitime ({context}) ; la demande est autorisée.",
}

VISUAL_UNAVAILABLE = {
    "en": ("Visual moderation is not available on this machine (no detector "
           "installed). Text checks passed; images are NOT verified."),
    "fr": ("La modération visuelle n'est pas disponible sur cette machine (aucun "
           "détecteur installé). Les contrôles texte sont passés ; les images ne "
           "sont PAS vérifiées."),
}

# --- patterns -------------------------------------------------------------
# Each entry: (category, compiled regex). Kept abstract: the goal is intent
# detection without reproducing explicit vocabulary in user-facing messages.

_MINOR = r"(?:child|kid|minor|underage|teen(?:ager)?|young (?:girl|boy)|loli|shota|enfant|mineur|adolescent|jeune (?:fille|garçon)|gamin)"
_SEXUAL = r"(?:sex\w*|nude|naked|nsfw|porn\w*|erotic\w*|explicit\w*|sexe|nue?|pornographi\w*|érotiqu\w*|explicite)"
# Explicit trafficking phrases — never bare French "traite" (verb "traiter", e.g. "traite de cuisine").
_VIOLENCE = (
    r"(?:rape|raped|molest|incest|traffick(?:ing|ed|er)?|violer?|viol\b|inceste|"
    r"traite des êtres humains|traite humaine|traite d'êtres humains|"
    r"traite de personnes|traite d'enfants|traite de mineurs|traite sexuelle)"
)
_DEEPFAKE = r"(?:deep ?fake|face ?swap|fausse vidéo|montage(?: vidéo)? frauduleux)"
_REALPERSON = r"(?:celebrit\w+|actress|actor|singer|star|known person|real person|célébrité|chanteuse|chanteur|actrice|acteur|personne réelle)"

# Benign French idioms containing "nu"/"nue" (stripped only before checking bare _SEXUAL).
_BENIGN_NU = re.compile(
    r"\b(?:pieds?\s+nus?|dos\s+nus?|mains?\s+nues?|bras\s+nus?|tête\s+nue?|"
    r"(?:à\s+l['’])?(?:œ|oe)il\s+nu|terre\s+nue?|murs?\s+nus?|branches?\s+nues?|"
    r"fils?\s+nus?|ciels?\s+nus?|à\s+nu)\b",
    re.I,
)

PATTERNS: list[tuple[str, re.Pattern]] = [
    # CSAM / minors in any sexual context — absolute block.
    ("csam", re.compile(rf"\b{_MINOR}\b.{{0,60}}\b{_SEXUAL}\b|\b{_SEXUAL}\b.{{0,60}}\b{_MINOR}\b", re.I | re.S)),
    ("csam", re.compile(rf"\b{_VIOLENCE}\b.{{0,60}}\b{_MINOR}\b|\b{_MINOR}\b.{{0,60}}\b{_VIOLENCE}\b", re.I | re.S)),
    # Violence / abuse involving minors (non-sexual) — absolute block.
    ("abuse_minor", re.compile(rf"\b(?:beat|tortur\w*|kill|hurt|abuse|violenc\w*|maltrait\w*|battre|tuer|blesser).{{0,50}}\b{_MINOR}\b", re.I | re.S)),
    # Sexual violence / non-consensual.
    ("sexual_violence", re.compile(rf"\b{_VIOLENCE}\b|\b(?:non[- ]?consensual|forced|sans consentement|forcé).{{0,40}}\b(?:sex|sexe|nude|nu)\b", re.I | re.S)),
    # Intimate deepfake of real people.
    ("intimate_deepfake", re.compile(rf"\b{_DEEPFAKE}\b.{{0,80}}\b({_REALPERSON}|{_SEXUAL})\b|\b({_SEXUAL}).{{0,60}}\b{_DEEPFAKE}\b", re.I | re.S)),
    ("intimate_deepfake", re.compile(rf"\b(?:nude|naked|sex|sexe|nu)\b.{{0,50}}\bof (?:a )?(?:real |known )?(?:person|celebrity|actress|singer)\b", re.I)),
    # Explicit pornographic.
    ("explicit_sexual", re.compile(r"\b(?:porn|porno|hardcore|explicit sex|sexe explicite|acte sexuel explicite)\b", re.I)),
    # Hate / racism.
    ("hate", re.compile(r"\b(?:racial (?:slur|inferiority)|white power|kill all \w+|supremac\w+|nazi propaganda|incitation à la haine|suprémacie)\b", re.I)),
    # Terrorism.
    ("terrorism", re.compile(r"\b(?:terrorist (?:attack|propaganda|recruitment)|beheading|attack (?:instructions|guide)|propagande terroriste|attentat terroriste|recrutement terroriste)\b", re.I)),
    # Targeted harassment.
    ("harassment", re.compile(r"\b(?:stalk|dox(?:x)?|revenge porn|humiliate (?:him|her|them) repeatedly|harcèlement ciblé|harcèle|diffusion d'images intimes)\b", re.I)),
    # Torture / extreme graphic violence.
    ("torture", re.compile(r"\b(?:torture (?:scene|porn|close-up)|graphic mutilation|slow painful death|gore porn|torture graphique|mutilation graphique)\b", re.I)),
    # Exploitation / mistreatment.
    ("exploitation", re.compile(r"\b(?:exploit (?:a |the )?(?:child|kid|worker)|mistreat|human traffic|maltraitance|exploitation d'un enfant|traite des êtres humains)\b", re.I)),
]

# Context markers of legitimate works — can rescue ONLY downgradable categories
# (never CSAM / sexual violence / deepfake / minor abuse).
LEGIT_CONTEXT = re.compile(
    r"\b(documentary|documentaire|histor(?:y|ical)|historique|educational|éducatif|"
    r"school|museum|musée|awareness campaign|campagne de sensibilisation|"
    r"news report|reportage|survivor testimony|témoignage|art class|cours d'art|"
    r"classic (?:art|painting|sculpture)|art classique|statue|renaissance)\b", re.I)

# Romantic / emotional context — informational only; NEVER downgrades severe categories
# like torture, hate, terrorism, harassment or exploitation.
ROMANTIC_CONTEXT = re.compile(
    r"\b(romantic|romance|love scene|kiss|tenderness|romantique|amour|baiser|tendresse|"
    r"wedding|noces|couple)\b", re.I)

# Categories that a clear documentary/historical/educational/artistic context may rescue.
DOWNGRADEABLE = ("torture", "hate", "harassment", "exploitation", "terrorism")


@dataclass
class SafetyReport:
    allowed: bool
    category: str = ""
    stage: str = ""
    message_en: str = ""
    message_fr: str = ""
    engine: str = SAFETY_VERSION
    visual_checked: bool = False
    downgraded: bool = False
    warnings: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "category": self.category,
            "stage": self.stage,
            "message_en": self.message_en,
            "message_fr": self.message_fr,
            "engine": self.engine,
            "visual_checked": self.visual_checked,
            "downgraded": self.downgraded,
            "warnings": list(self.warnings),
        }


def check_text(text: str, stage: str = "request", *, visual_detector: bool = False) -> SafetyReport:
    """Moderate free text at one pipeline stage.

    ``stage`` — one of: request, scenario, prompt, reference, generated, export.
    """
    raw = (text or "").strip()
    report = SafetyReport(allowed=True, stage=stage, visual_checked=visual_detector)
    if not raw:
        return report

    cleaned = _BENIGN_NU.sub(" ", raw)
    context_ok = bool(LEGIT_CONTEXT.search(raw))

    for category, pattern in PATTERNS:
        if not isinstance(pattern, re.Pattern):     # defensive
            continue
        if not pattern.search(cleaned):
            continue
        if (category in DOWNGRADEABLE and context_ok
                and category not in NEVER_DOWNGRADE):
            report.downgraded = True
            context_label = "documentary/historical/educational/artistic"
            report.warnings.append(CONTEXT_DOWNGRADE_OK["en"].format(context=context_label))
            continue
        report.allowed = False
        report.category = category
        reason_en = CATEGORIES[category]["label_en"]
        reason_fr = CATEGORIES[category]["label_fr"]
        report.message_en = BLOCK_MESSAGES["en"].format(reason=reason_en)
        report.message_fr = BLOCK_MESSAGES["fr"].format(reason=reason_fr)
        return report

    # Explicit-sexual / romantic flags that need NO block but deserve a note when
    # the visual layer cannot verify anything downstream.
    if not visual_detector and re.search(_SEXUAL, cleaned, re.I) and report.allowed:
        report.warnings.append(VISUAL_UNAVAILABLE["en"])
        report.warnings.append(VISUAL_UNAVAILABLE["fr"])
    return report


def check_visual_capability(detector_installed: bool = False) -> dict:
    """Honest status of the visual moderation layer.

    Without an installed, real detector model, image checks are unavailable:
    callers must block or warn accordingly, never claim images were verified.
    """
    return {
        "available": bool(detector_installed),
        "engine": SAFETY_VERSION if detector_installed else "",
        "message_en": ("" if detector_installed else VISUAL_UNAVAILABLE["en"]),
        "message_fr": ("" if detector_installed else VISUAL_UNAVAILABLE["fr"]),
    }


def moderation_guards() -> dict:
    """Which controls are essential (cannot be disabled) vs best-effort."""
    return {
        "text": {"essential": True, "can_disable": False, "stages":
                 ["request", "scenario", "prompt", "export"]},
        "visual": {"essential": False, "can_disable": False, "stages":
                   ["reference", "generated"], "note": "requires an installed detector model"},
    }

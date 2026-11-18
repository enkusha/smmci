"""Standalone aspect-based sentiment analysis pipeline.

Stages (in order):
    EthiopicNormalizer  → script-aware unicode/URL/repetition cleanup
    SpamFilter          → hash/trigram dedup + short/url-only/emoji-only/phone rules
    LanguageDetector    → fastText (lid.176.bin) + Ge'ez script ratio routing
    Translator          → NLLB-200-1.3B for orm/tir → English
    AspectExtractor     → zero-shot NLI aspect classification over domain taxonomy
    SentimentClassifier → multi-model: Amharic (AfroXLMR) / English entity-scoped (NLI)
                          / English doc-level (twitter-roberta) + irony check + ensemble

fastText weights default to ``app/data/models/lid.176.bin`` — override with the
``ABSA_MODEL_DIR`` environment variable.
"""
from __future__ import annotations

import hashlib
import os
import re
import unicodedata
import urllib.request
from collections import Counter, deque
from pathlib import Path
from typing import Any, Optional

# Disable transformers 5.x async tensor materialisation. On Windows this
# triggers ``Windows fatal exception: access violation`` inside the
# ThreadPoolExecutor while loading DeBERTa / NLLB weights. Set BEFORE the
# ``transformers`` import below so the flag is honoured.
os.environ.setdefault('HF_DEACTIVATE_ASYNC_LOAD', '1')

try:
    import fasttext
except Exception:
    fasttext = None

# Rapidfuzz is only needed for the optional taxonomy-based aspect extractor;
# imported lazily so the module loads without it (taxonomy strategy will raise
# a clear error if invoked).
try:  # noqa: SIM105 — keep simple try for static checkers
    from rapidfuzz import process as fuzz_process, fuzz  # type: ignore
except Exception:  # pragma: no cover — exercised only when rapidfuzz is missing
    fuzz_process = None  # type: ignore[assignment]
    fuzz = None  # type: ignore[assignment]

from transformers import (
    pipeline as hf_pipeline,
    AutoTokenizer,
    AutoModelForSeq2SeqLM,
)
import torch


# ── Domain taxonomies ─────────────────────────────────────────────────────────
DOMAIN_TAXONOMIES: dict[str, list[str]] = {
    'media': ['content_quality', 'reporting_accuracy', 'presenter', 'production_quality', 'bias', 'coverage', 'language', 'website', 'app'],
    'banking': ['customer_service', 'mobile_app', 'interest_rate', 'fees', 'branch_access', 'transaction_speed', 'security', 'loan_process'],
    'government': ['policy', 'corruption', 'public_service', 'response_time', 'transparency', 'leadership', 'infrastructure'],
    'general': ['price', 'quality', 'service', 'delivery', 'ui', 'performance', 'support', 'reliability', 'communication'],
    'tech_product': [
        'performance_features', 'software_app_experience', 'design_size_comfort',
        'hardware_quality', 'display_screen', 'battery_life', 'camera_quality',
        'price_value', 'comparison_competitor', 'brand_reputation',
        'availability_purchase', 'subscription_cost', 'privacy_data',
        'health_fitness_tracking', 'general_opinion',
    ],
    'sports': [
        'player_performance', 'team_performance', 'match_prediction',
        'selection_decision', 'fan_reaction', 'comparison', 'general_opinion',
        'coach_management', 'transfer_news', 'league_competition',
    ],
    'combined': [
        'performance_features', 'software_app_experience', 'design_size_comfort',
        'hardware_quality', 'display_screen', 'battery_life', 'camera_quality',
        'price_value', 'comparison_competitor', 'brand_reputation',
        'availability_purchase', 'subscription_cost', 'privacy_data',
        'health_fitness_tracking', 'general_opinion',
        'player_performance', 'team_performance', 'match_prediction',
        'selection_decision', 'fan_reaction', 'comparison',
        'coach_management', 'transfer_news',
    ],
}

SOURCE_DOMAIN_MAP: dict[str, str] = {
    'espn':              'sports',
    'bbc sport':         'sports',
    'sky sports':        'sports',
    'goal':              'sports',
    'marques brownlee':  'tech_product',
    'mkbhd':             'tech_product',
    'gsmarena':          'tech_product',
    'ebc':               'media',
    'fana':              'media',
    'walta':             'media',
    'kana':              'media',
    'ebs':               'media',
    'cbe':               'banking',
    'commercial bank':   'banking',
}

CANONICAL_ASPECTS: dict[str, list[str]] = {
    'user_interface': ['ui', 'interface', 'user interface', 'design', 'layout', 'መልክዕ', 'ገጽ', 'ዲዛይን'],
    'pricing': ['price', 'pricing', 'cost', 'fee', 'charge', 'expensive', 'cheap', 'ዋጋ', 'ክፍያ', 'ዋጋ ውድ', 'ዋጋ ርካሽ'],
    'mobile_app': ['app', 'application', 'mobile app', 'mobile application', 'አፕሊኬሽን', 'ሞባይል አፕ', 'አፕ'],
    'customer_service': ['customer service', 'support', 'help', 'staff', 'agent', 'ደግፍ', 'አገልግሎት', 'ሠራተኛ', 'ሠራተኞች'],
    'security': ['security', 'safety', 'privacy', 'hack', 'fraud', 'ጥበቃ', 'ደህንነት', 'ፕራይቫሲ'],
    'features': ['features', 'functionality', 'options', 'functions', 'ባህሪያት', 'አማራጭ', 'ተግባር'],
    'performance': ['speed', 'performance', 'fast', 'slow', 'loading', 'lag', 'ፍጥነት', 'አፈጻጸም', 'ዝግ', 'ፈጣን'],
    'reliability': ['reliability', 'uptime', 'downtime', 'crash', 'stable', 'አስተማማኝነት', 'ጥገኝነት', 'ችግር'],
    'content_quality': ['content', 'quality', 'news', 'reporting', 'accurate', 'fake', 'ይዘት', 'ጥራት', 'ዜና', 'ሪፖርት'],
    'coverage': ['coverage', 'topic', 'story', 'event', 'ሽፋን', 'ርዕሰ ጉዳይ', 'ዘገባ'],
    'performance_features': ['performance', 'feature', 'features', 'functionality', 'specs', 'powerful', 'fast', 'slow', 'speed', 'works'],
    'software_app_experience': ['software', 'app', 'update', 'os', 'android', 'ios', 'ui', 'ux', 'interface', 'ai', 'experience'],
    'design_size_comfort': ['design', 'size', 'build', 'look', 'feel', 'comfort', 'wearable', 'slim', 'heavy', 'light', 'band', 'strap', 'screen', 'display'],
    'hardware_quality': ['hardware', 'build quality', 'material', 'durability', 'chip', 'processor', 'sensor', 'battery'],
    'display_screen': ['display', 'screen', 'amoled', 'resolution', 'brightness', 'oled', 'lcd'],
    'price_value': ['price', 'cost', 'value', 'worth', 'expensive', 'cheap', 'affordable', 'overpriced', 'budget', 'money'],
    'subscription_cost': ['subscription', 'subscription cost', 'monthly fee', 'annual fee', 'recurring', 'pay monthly', 'pay yearly'],
    'privacy_data': ['privacy', 'data', 'tracking', 'surveillance', 'personal data', 'collect', 'spy', 'ai features'],
    'brand_reputation': ['brand', 'company', 'trust', 'reputation', 'apple', 'samsung', 'google', 'huawei', 'xiaomi', 'fitbit', 'garmin', 'whoop'],
    'comparison_competitor': ['better than', 'worse than', 'compared to', 'vs', 'versus', 'alternative', 'competitor', 'same as', 'like'],
    'health_fitness_tracking': ['fitness', 'health', 'heart rate', 'steps', 'sleep', 'workout', 'calories', 'blood oxygen', 'ecg', 'tracker'],
    'availability_purchase': ['available', 'buy', 'purchase', 'release', 'launch', 'stock', 'ship', 'order', 'store'],
    'general_opinion': ['overall', 'general', 'opinion', 'think', 'feel', 'good', 'bad', 'great', 'terrible', 'love', 'hate', 'like', 'dislike'],
    'player_performance': ['player', 'goal', 'assist', 'scored', 'played', 'performance', 'skill', 'talent', 'technique', 'form'],
    'team_performance': ['team', 'squad', 'lineup', 'formation', 'tactics', 'win', 'lose', 'draw', 'result', 'match', 'game'],
    'match_prediction': ['predict', 'prediction', 'think they', 'will win', 'will lose', 'chance', 'odds', 'hope'],
    'selection_decision': ['selected', 'omitted', 'dropped', 'bench', 'starting', 'squad selection', 'pick', 'chosen'],
    'fan_reaction': ['fan', 'fans', 'support', 'emotion', 'reaction', 'shocked', 'happy', 'sad', 'angry', 'tears'],
    'comparison': ['better player', 'best', 'greatest', 'compared', 'like messi', 'like ronaldo', 'vs'],
}

SENTIMENT_LABELS = ['positive', 'negative', 'neutral', 'mixed']
SUPPORTED_LANGUAGES = ['amh', 'orm', 'tir', 'eng', 'amh-eng']
MODELS = {
    'language_detection': 'lid.176.bin',
    'translation': 'facebook/nllb-200-1.3B',
    'amharic_classifier': 'Davlan/afrisenti-twitter-sentiment-afroxlmr-large',
    'english_classifier': 'MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli',
    'fallback_classifier': 'cardiffnlp/twitter-roberta-base-sentiment-latest',
    'irony_classifier':   'cardiffnlp/twitter-roberta-base-irony',
}
TRANSLATION_LANG_MAP = {
    'orm': 'orm_Latn',
    'tir': 'tir_Ethi',
    'eng': 'eng_Latn',
    'amh': 'amh_Ethi',
}
CONFIDENCE_THRESHOLD = 0.65
CODE_SWITCH_LATIN_RATIO = 0.15
SPAM_DUPLICATE_THRESHOLD = 0.85
EMOJI_SENTIMENT_MAP = {
    '😂': 'positive', '❤️': 'positive', '👍': 'positive', '🔥': 'positive',
    '😍': 'positive', '🙏': 'positive', '✅': 'positive', '💯': 'positive',
    '👎': 'negative', '😡': 'negative', '💔': 'negative', '🤮': 'negative',
    '😢': 'negative', '❌': 'negative', '🤬': 'negative',
    '😐': 'neutral', '🤔': 'neutral', '👀': 'neutral',
}
LID_URL = 'https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.bin'


def _default_model_dir() -> Path:
    """Resolve where the fastText lid.176.bin weights live.

    Override with ``ABSA_MODEL_DIR``. Defaults to ``<repo>/app/data/models``.
    """
    env_override = os.environ.get('ABSA_MODEL_DIR')
    if env_override:
        return Path(env_override)
    here = Path(__file__).resolve()
    return here.parents[2] / 'data' / 'models'


MODEL_DIR = _default_model_dir()
MODEL_DIR.mkdir(parents=True, exist_ok=True)
LID_PATH = MODEL_DIR / 'lid.176.bin'


def ensure_fasttext_model() -> Path:
    if not LID_PATH.exists():
        print('Downloading fastText language ID model…')
        urllib.request.urlretrieve(LID_URL, LID_PATH)
    return LID_PATH


def _normalize_clf_output(raw: Any) -> list[dict]:
    """Normalize text-classification pipeline output across transformers versions.

    transformers ≤4.x  →  [[{'label': ..., 'score': ...}, ...]]  (nested)
    transformers  5.x  →   [{'label': ..., 'score': ...}, ...]   (flat)

    Returns always a flat List[dict].
    """
    if not raw:
        return []
    first = raw[0]
    if isinstance(first, list):
        return first
    if isinstance(first, dict) and 'label' in first:
        return raw
    return []


class EthiopicNormalizer:
    ETHIOPIC_CHAR_MAP = {
        'ተ': 'ተ',
        'ሀ': 'ሀ', 'ሃ': 'ሀ', 'ኅ': 'ሀ', 'ኃ': 'ሀ', 'ሐ': 'ሀ', 'ሓ': 'ሀ', 'ኻ': 'ሀ', 'ኸ': 'ሀ',
        'ሠ': 'ሰ', 'ሣ': 'ሳ',
        'ጸ': 'ጸ', 'ጻ': 'ጻ', 'ፀ': 'ጸ', 'ፃ': 'ጻ',
    }

    def normalize(self, text: str) -> str:
        if not text:
            return '[empty]'
        text = unicodedata.normalize('NFC', text)
        for k, v in self.ETHIOPIC_CHAR_MAP.items():
            text = text.replace(k, v)
        text = text.replace('።', '.')
        text = re.sub(r'http\S+|www\S+|https\S+', '', text, flags=re.MULTILINE)
        text = re.sub(r'(.)\1{2,}', r'\1\1', text)
        text = text.strip()
        return text if text else '[empty]'

    def extract_emojis(self, text: str) -> list[str]:
        return [c for c in text if c in '😂❤️👍🔥😍🙏✅💯👎😡💔🤮😢❌🤬😐🤔👀']

    def is_ge_ez_script(self, char: str) -> bool:
        cp = ord(char)
        return 0x1200 <= cp <= 0x137F or 0x1380 <= cp <= 0x139F

    def script_ratio(self, text: str) -> dict[str, float]:
        ethiopic = latin = other = total = 0
        for char in text:
            if char.isspace() or char.isdigit() or unicodedata.category(char).startswith('P'):
                continue
            total += 1
            if self.is_ge_ez_script(char):
                ethiopic += 1
            elif 0x0041 <= ord(char) <= 0x007A:
                latin += 1
            else:
                other += 1
        if total == 0:
            return {'ethiopic_ratio': 0.0, 'latin_ratio': 0.0, 'other_ratio': 0.0}
        return {'ethiopic_ratio': ethiopic / total, 'latin_ratio': latin / total, 'other_ratio': other / total}


class SpamFilter:
    def __init__(self) -> None:
        self._seen_hashes: set[str] = set()
        self._recent_comments: deque = deque(maxlen=100)
        self.normalizer = EthiopicNormalizer()

    def is_spam(self, text: str) -> dict[str, Any]:
        norm_text = self.normalizer.normalize(text)
        if norm_text == '[empty]' or len(norm_text) < 3:
            return {'is_spam': True, 'reason': 'too_short', 'confidence': 1.0}
        url_stripped = re.sub(r'http\S+|www\S+|https\S+', '', text).strip()
        if not url_stripped:
            return {'is_spam': True, 'reason': 'url_only', 'confidence': 1.0}
        emojis = self.normalizer.extract_emojis(text)
        text_without_emojis = ''.join(c for c in text if c not in emojis).strip()
        if not text_without_emojis and emojis:
            return {'is_spam': True, 'reason': 'emoji_only', 'confidence': 1.0}
        text_hash = hashlib.sha256(norm_text.encode()).hexdigest()
        if text_hash in self._seen_hashes:
            return {'is_spam': True, 'reason': 'exact_duplicate', 'confidence': 1.0}
        words = norm_text.split()
        trigrams = set(tuple(words[i:i + 3]) for i in range(len(words) - 2))
        if trigrams:
            for recent_trigrams in self._recent_comments:
                if len(trigrams & recent_trigrams) / len(trigrams | recent_trigrams) > SPAM_DUPLICATE_THRESHOLD:
                    return {'is_spam': True, 'reason': 'near_duplicate', 'confidence': 0.95}
        if re.search(r'(.)\1{6,}', text):
            return {'is_spam': True, 'reason': 'excessive_repetition', 'confidence': 1.0}
        phone_match = re.search(r'(09\d{8}|\+2519\d{8})', text)
        if phone_match and len(text) < 30:
            return {'is_spam': True, 'reason': 'phone_number_spam', 'confidence': 1.0}
        script_ratios = self.normalizer.script_ratio(text)
        if script_ratios['latin_ratio'] > 0.8 and text.isupper():
            return {'is_spam': True, 'reason': 'all_caps_latin', 'confidence': 0.95}
        self._seen_hashes.add(text_hash)
        if trigrams:
            self._recent_comments.append(trigrams)
        return {'is_spam': False, 'reason': None, 'confidence': 1.0}


class LanguageDetector:
    FASTTEXT_LANG_MAP = {
        '__label__am': 'amh', '__label__om': 'orm', '__label__ti': 'tir',
        '__label__en': 'eng', '__label__so': 'som', '__label__fr': 'fra',
    }

    def __init__(self) -> None:
        self.model = None
        if fasttext is not None:
            try:
                ensure_fasttext_model()
                self.model = fasttext.load_model(str(LID_PATH))
            except Exception:
                self.model = None
        self.normalizer = EthiopicNormalizer()

    @staticmethod
    def _ft_predict(model: Any, text: str) -> tuple[list[str], list[float]]:
        """fasttext-wheel's ``predict`` calls ``np.array(probs, copy=False)``
        which raises on numpy >= 2.0. Call the underlying C predict directly
        so we don't depend on its broken ndarray wrapping.
        """
        try:
            labels, probs = model.f.predict(text, 1, 0.0, 'strict')
            return list(labels), [float(p) for p in probs]
        except Exception:
            # Last-resort fallback: try the official API and tolerate failure.
            try:
                labels, probs = model.predict(text)
                return list(labels), [float(p) for p in probs]
            except Exception:
                return [], []

    def detect(self, text: str) -> dict[str, Any]:
        ratios = self.normalizer.script_ratio(text)
        emojis = self.normalizer.extract_emojis(text)
        hint_counts = {'positive': 0, 'negative': 0, 'neutral': 0}
        for e in emojis:
            if e in EMOJI_SENTIMENT_MAP:
                hint_counts[EMOJI_SENTIMENT_MAP[e]] += 1
        emoji_sentiment_hint = max(hint_counts, key=hint_counts.get) if sum(hint_counts.values()) > 0 else None
        ft_lang = 'eng'
        ft_conf = 0.0
        if self.model:
            labels, probs = self._ft_predict(self.model, text.replace('\n', ' '))
            if labels:
                raw_lang = labels[0]
                ft_lang = self.FASTTEXT_LANG_MAP.get(raw_lang, 'eng')
                ft_conf = probs[0] if probs else 0.0
        ethiopic_ratio = ratios['ethiopic_ratio']
        latin_ratio = ratios['latin_ratio']
        if ft_lang == 'tir':
            lang = 'tir'
            is_code_switched = False
        elif ethiopic_ratio > 0.70 and latin_ratio > CODE_SWITCH_LATIN_RATIO:
            lang = 'amh-eng'
            is_code_switched = True
        elif ethiopic_ratio > 0.85:
            lang = 'amh'
            is_code_switched = False
        elif latin_ratio > 0.85:
            lang = ft_lang
            is_code_switched = False
        else:
            lang = ft_lang
            is_code_switched = True
        return {
            'lang': lang, 'confidence': ft_conf,
            'is_code_switched': is_code_switched,
            'script_ratios': ratios,
            'emoji_sentiment_hint': emoji_sentiment_hint,
        }


class Translator:
    def __init__(self) -> None:
        self.tokenizer = AutoTokenizer.from_pretrained(MODELS['translation'])
        self.model = AutoModelForSeq2SeqLM.from_pretrained(MODELS['translation'])
        self.model.eval()

    def translate_to_english(self, text: str, source_lang: str) -> dict[str, Any]:
        src_lang = TRANSLATION_LANG_MAP.get(source_lang, source_lang)
        self.tokenizer.src_lang = src_lang
        inputs = self.tokenizer(text, return_tensors='pt', truncation=True, max_length=64)
        inputs = {key: value.to(self.model.device) for key, value in inputs.items()}
        forced_bos_token_id = self.tokenizer.convert_tokens_to_ids('eng_Latn')
        with torch.inference_mode():
            translated_tokens = self.model.generate(
                **inputs,
                forced_bos_token_id=forced_bos_token_id,
                max_new_tokens=128,
                num_beams=1,
                do_sample=False,
                use_cache=False,
            )
        translated_text = self.tokenizer.batch_decode(translated_tokens, skip_special_tokens=True)[0]
        return {'original': text, 'translated': translated_text, 'source_lang': source_lang, 'target_lang': 'eng'}


class AspectExtractor:
    """Zero-shot NLI-based aspect extractor.

    Scores "This comment is specifically about {aspect}." for each domain
    candidate. Threshold 0.40, top-2 cap, fallback to highest scorer.
    """
    ASPECT_DETECT_THRESHOLD = 0.40

    HYPOTHESIS_TEMPLATES = {
        'eng': 'This comment is specifically about {}.',
        'amh': 'ይህ አስተያየት ስለ {} ነው።',
    }

    ASPECT_DISPLAY_NAMES = {
        'performance_features':     'product performance and features',
        'software_app_experience':  'software, apps, or the user interface',
        'design_size_comfort':      'design, size, or physical comfort',
        'hardware_quality':         'hardware build quality or materials',
        'display_screen':           'display or screen quality',
        'price_value':              'price or value for money',
        'subscription_cost':        'subscription cost or ongoing fees',
        'privacy_data':             'privacy, data collection, or AI features',
        'brand_reputation':         'brand reputation or trustworthiness',
        'comparison_competitor':    'comparison to a competitor product',
        'health_fitness_tracking':  'health or fitness tracking capability',
        'availability_purchase':    'product availability or purchase experience',
        'battery_life':             'battery life or charging',
        'camera_quality':           'camera or photo quality',
        'general_opinion':          'overall opinion about the product or brand',
        'player_performance':       "a specific player's performance",
        'team_performance':         "the team's overall performance or tactics",
        'match_prediction':         'predicting the match or tournament result',
        'selection_decision':       'squad selection or player omission decisions',
        'fan_reaction':             'fan emotion or fan reaction',
        'comparison':               'comparing players or teams',
        'coach_management':         'the coach or management decisions',
        'transfer_news':            'transfer news or player signings',
        'league_competition':       'league or competition standings',
        'content_quality':          'content quality or accuracy of reporting',
        'reporting_accuracy':       'reporting accuracy or journalistic standards',
        'presenter':                'the presenter or host',
        'production_quality':       'production quality or visuals',
        'bias':                     'media bias or editorial slant',
        'coverage':                 'topic coverage or story selection',
        'language':                 'language use or presentation style',
        'website':                  'website or digital platform experience',
        'app':                      "the media outlet's app",
        'customer_service':         'customer service or support staff',
        'mobile_app':               "the bank's mobile app",
        'interest_rate':            'interest rates on savings or loans',
        'fees':                     'bank fees or charges',
        'branch_access':            'branch access or ATM availability',
        'transaction_speed':        'transaction speed or processing time',
        'security':                 'account security or fraud protection',
        'loan_process':             'loan application or approval process',
        'price':                    'price or cost',
        'quality':                  'product or service quality',
        'service':                  'customer service',
        'delivery':                 'delivery or shipping',
        'ui':                       'user interface or app design',
        'performance':              'performance or speed',
        'support':                  'technical support',
        'reliability':              'reliability or stability',
        'communication':            'communication or responsiveness',
        'policy':                   'government policy',
        'corruption':               'corruption or misconduct',
        'public_service':           'public services',
        'response_time':            'government response time',
        'transparency':             'transparency or accountability',
        'leadership':               'political leadership',
        'infrastructure':           'infrastructure or public works',
    }

    def __init__(
        self,
        domain: str = 'general',
        strategy: str = 'nli',
        shared_nli_pipeline: Any | None = None,
    ) -> None:
        self.domain = domain
        self.strategy = strategy
        # The NLI model is ~870 MB; share one instance with SentimentClassifier
        # to halve memory and avoid a second from_pretrained() call (which
        # triggers a Windows access violation under transformers 5.x).
        self._nli_pipeline = shared_nli_pipeline
        self._candidates = DOMAIN_TAXONOMIES.get(domain, DOMAIN_TAXONOMIES['general'])
        self.synonym_map: dict[str, str] = {}
        self.all_synonyms: list[str] = []
        self._build_synonym_index()

    def attach_nli_pipeline(self, nli_pipeline: Any) -> None:
        """Inject an already-loaded NLI pipeline (used to share across stages)."""
        self._nli_pipeline = nli_pipeline

    def _build_synonym_index(self) -> None:
        for category, synonyms in CANONICAL_ASPECTS.items():
            if category in self._candidates:
                for synonym in synonyms:
                    syn = synonym.lower()
                    self.synonym_map[syn] = category
                    self.all_synonyms.append(syn)

    def _load_nli(self) -> None:
        if self._nli_pipeline is None:
            self._nli_pipeline = hf_pipeline(
                'zero-shot-classification',
                model=MODELS['english_classifier'],
                multi_label=True,
            )

    def _nli_extract(self, text: str, lang: str) -> list[dict[str, Any]]:
        self._load_nli()
        candidate_labels = [
            self.ASPECT_DISPLAY_NAMES.get(c, c.replace('_', ' '))
            for c in self._candidates
        ]
        template_lang = 'amh' if lang in ('amh', 'amh-eng') else 'eng'
        hypothesis_template = self.HYPOTHESIS_TEMPLATES[template_lang]

        result = self._nli_pipeline(
            text[:512],
            candidate_labels=candidate_labels,
            hypothesis_template=hypothesis_template,
            multi_label=True,
        )

        display_to_category = {
            self.ASPECT_DISPLAY_NAMES.get(c, c.replace('_', ' ')): c
            for c in self._candidates
        }
        detected: list[dict[str, Any]] = []
        for label, score in zip(result['labels'], result['scores']):
            if score >= self.ASPECT_DETECT_THRESHOLD:
                category = display_to_category.get(label, label.replace(' ', '_'))
                detected.append({
                    'aspect_term': label,
                    'aspect_category': category,
                    'span_start': None,
                    'span_end': None,
                    'match_score': round(score, 3),
                })

        # Cap at top-2 to keep majority_sentiment() vote clean
        detected = detected[:2]

        # Always return at least one: top-scoring aspect even if below threshold
        if not detected:
            if result['labels']:
                top_label = result['labels'][0]
                top_score = result['scores'][0]
                category = display_to_category.get(top_label, 'general_opinion')
                detected.append({
                    'aspect_term': top_label,
                    'aspect_category': category,
                    'span_start': None,
                    'span_end': None,
                    'match_score': round(top_score, 3),
                })
            else:
                detected.append({
                    'aspect_term': None, 'aspect_category': 'general_opinion',
                    'span_start': None, 'span_end': None, 'match_score': 1.0,
                })
        return detected

    def _taxonomy_extract(self, text: str) -> list[dict[str, Any]]:
        if fuzz_process is None or fuzz is None:
            raise RuntimeError(
                'rapidfuzz is required for the taxonomy extraction strategy. '
                'Install with `pip install rapidfuzz` or use the default '
                "extraction_strategy='nli'."
            )
        words = re.split(r'\s+', text)
        results: list[dict[str, Any]] = []
        found_categories: set[str] = set()
        tokens_to_test: list[tuple[str, int, int]] = []
        start_idx = 0
        for i in range(len(words)):
            word = words[i]
            tokens_to_test.append((word, start_idx, start_idx + len(word)))
            if i < len(words) - 1:
                bigram = f'{word} {words[i + 1]}'
                tokens_to_test.append((bigram, start_idx, start_idx + len(bigram)))
            start_idx += len(word) + 1
        for token, start, end in tokens_to_test:
            token_lower = token.lower().strip(',.!?;"')
            if not token_lower:
                continue
            match = fuzz_process.extractOne(token_lower, self.all_synonyms, scorer=fuzz.partial_ratio)
            if match and match[1] >= 75:
                category = self.synonym_map[match[0]]
                if category not in found_categories:
                    results.append({
                        'aspect_term': token, 'aspect_category': category,
                        'span_start': start, 'span_end': end,
                        'match_score': round(match[1] / 100.0, 2),
                    })
                    found_categories.add(category)
        if not results:
            results.append({
                'aspect_term': None, 'aspect_category': 'general_opinion',
                'span_start': None, 'span_end': None, 'match_score': 1.0,
            })
        return results

    def extract(self, text: str, lang: str) -> list[dict[str, Any]]:
        if not text.strip():
            return [{
                'aspect_term': None, 'aspect_category': 'general_opinion',
                'span_start': None, 'span_end': None, 'match_score': 1.0,
            }]
        if self.strategy == 'taxonomy':
            return self._taxonomy_extract(text)
        return self._nli_extract(text, lang)


class SentimentClassifier:
    def __init__(self, shared_nli_pipeline: Any | None = None) -> None:
        self._amharic_model = None
        # Same DeBERTa-v3-large NLI weights as the AspectExtractor — share one
        # in-memory copy across stages.
        self._nli_pipeline = shared_nli_pipeline
        self._fallback_pipeline = None
        self._irony_pipeline = None

    def attach_nli_pipeline(self, nli_pipeline: Any) -> None:
        self._nli_pipeline = nli_pipeline

    def _load_amharic_model(self) -> None:
        if not self._amharic_model:
            self._amharic_model = hf_pipeline(
                'text-classification',
                model=MODELS['amharic_classifier'],
                top_k=None,
                truncation=True,
                max_length=512,
            )

    def _load_nli_pipeline(self) -> None:
        if not self._nli_pipeline:
            self._nli_pipeline = hf_pipeline(
                'zero-shot-classification',
                model=MODELS['english_classifier'],
            )

    def _load_fallback_pipeline(self) -> None:
        if not self._fallback_pipeline:
            self._fallback_pipeline = hf_pipeline(
                'text-classification',
                model=MODELS['fallback_classifier'],
                top_k=None,
                truncation=True,
                max_length=512,
            )

    def _load_irony_pipeline(self) -> None:
        if not self._irony_pipeline:
            self._irony_pipeline = hf_pipeline(
                'text-classification',
                model=MODELS['irony_classifier'],
                top_k=None,
                truncation=True,
                max_length=512,
            )

    def _is_ironic(self, text: str) -> bool:
        """Return True if the text is likely ironic/sarcastic.

        Uses cardiffnlp/twitter-roberta-base-irony (TweetEval irony F1: 0.75).
        Called only when twitter-roberta sentiment confidence < 0.72, to catch
        cases like 'I love how big tech convinced us...' (ironic positive → negative).
        Irony score threshold: 0.60 (conservative to avoid over-flipping).
        """
        self._load_irony_pipeline()
        try:
            raw = self._irony_pipeline(text[:512])
            items = _normalize_clf_output(raw)
            irony_score = 0.0
            for item in items:
                if 'irony' in item['label'].lower() and 'non' not in item['label'].lower():
                    irony_score = item['score']
            return irony_score > 0.60
        except Exception:
            return False

    def _scores_from_clf(self, raw: Any) -> dict[str, float]:
        items = _normalize_clf_output(raw)
        label_scores: dict[str, float] = {}
        for item in items:
            raw_label = item['label'].lower()
            if 'neg' in raw_label:
                label_scores['negative'] = item['score']
            elif 'pos' in raw_label:
                label_scores['positive'] = item['score']
            elif 'neu' in raw_label:
                label_scores['neutral'] = item['score']
        return {
            'negative': float(label_scores.get('negative', 0.0)),
            'neutral':  float(label_scores.get('neutral',  0.0)),
            'positive': float(label_scores.get('positive', 0.0)),
        }

    def _amharic_classify(self, text: str, aspect: str) -> dict[str, Any]:
        self._load_amharic_model()
        if aspect and aspect not in ('general', 'general_opinion', 'the general experience'):
            enriched_text = f'[aspect: {aspect}] {text}'
        else:
            enriched_text = text
        raw = self._amharic_model(enriched_text[:512])
        scores = self._scores_from_clf(raw)
        if not any(scores.values()):
            return self._nli_classify(text, aspect, '')
        sentiment = max(scores.items(), key=lambda x: x[1])[0]
        return {
            'aspect': aspect, 'sentiment': sentiment, 'confidence': scores[sentiment],
            'scores': scores, 'flagged_for_review': scores[sentiment] < CONFIDENCE_THRESHOLD,
            'model_used': 'Davlan/afrisenti-twitter-sentiment-afroxlmr-large',
        }

    def _nli_classify(self, text: str, aspect: str, target_entity: str = '') -> dict[str, Any]:
        self._load_nli_pipeline()
        if target_entity:
            hypothesis_template = 'The author feels {} about ' + target_entity + ' regarding ' + aspect + '.'
        else:
            hypothesis_template = 'The author feels {} about ' + aspect + '.'
        labels = ['positive', 'negative', 'neutral']
        result = self._nli_pipeline(text, candidate_labels=labels, hypothesis_template=hypothesis_template)
        scores = dict(zip(result['labels'], result['scores']))
        sentiment = result['labels'][0]
        return {
            'aspect': aspect, 'sentiment': sentiment, 'confidence': scores[sentiment],
            'scores': scores, 'flagged_for_review': scores[sentiment] < CONFIDENCE_THRESHOLD,
            'model_used': 'cross-encoder/nli-deberta-v3-small',
        }

    def _fallback_classify(self, text: str, aspect: str) -> dict[str, Any]:
        """twitter-roberta — primary classifier for English (TweetEval F1 ~0.79)."""
        self._load_fallback_pipeline()
        raw = self._fallback_pipeline(text[:512])
        scores = self._scores_from_clf(raw)
        if not any(scores.values()):
            return self._nli_classify(text, aspect, '')
        sentiment = max(scores.items(), key=lambda x: x[1])[0]
        return {
            'aspect': aspect, 'sentiment': sentiment, 'confidence': scores[sentiment],
            'scores': scores, 'flagged_for_review': scores[sentiment] < CONFIDENCE_THRESHOLD,
            'model_used': 'cardiffnlp/twitter-roberta-base-sentiment-latest',
        }

    def classify(self, text: str, aspect: str, lang: str, target_entity: str = '') -> dict[str, Any]:
        if not aspect or aspect == '[empty]':
            aspect = 'general_opinion'

        if lang in ['amh', 'amh-eng']:
            return self._amharic_classify(text, aspect)

        GENERIC = {
            'general', 'general_opinion', 'general experience',
            'the general experience', 'overall opinion about the product or brand',
        }

        if target_entity:
            nli_result = self._nli_classify(text, aspect, target_entity)
            nli_conf = nli_result['confidence']
            if nli_conf >= 0.55:
                return nli_result
            roberta_result = self._fallback_classify(text, aspect)
            rs = roberta_result['scores']
            ns = nli_result['scores']
            ensemble = {k: 0.4 * rs.get(k, 0.0) + 0.6 * ns.get(k, 0.0)
                        for k in ('positive', 'negative', 'neutral')}
            sentiment = max(ensemble.items(), key=lambda x: x[1])[0]
            return {
                'aspect': aspect, 'sentiment': sentiment, 'confidence': ensemble[sentiment],
                'scores': ensemble, 'flagged_for_review': ensemble[sentiment] < CONFIDENCE_THRESHOLD,
                'model_used': 'ensemble:nli-entity-scoped+twitter-roberta',
            }
        else:
            roberta_result = self._fallback_classify(text, aspect)
            roberta_conf = roberta_result['confidence']
            roberta_sent = roberta_result['sentiment']

            if roberta_sent == 'positive' and roberta_conf < 0.90:
                if self._is_ironic(text):
                    rs = roberta_result['scores']
                    flipped_scores = {
                        'positive': rs.get('negative', 0.0),
                        'negative': rs.get('positive', 0.0),
                        'neutral':  rs.get('neutral',  0.0),
                    }
                    return {
                        'aspect': aspect, 'sentiment': 'negative',
                        'confidence': flipped_scores['negative'],
                        'scores': flipped_scores,
                        'flagged_for_review': flipped_scores['negative'] < CONFIDENCE_THRESHOLD,
                        'model_used': 'twitter-roberta+irony-flip',
                    }

            if roberta_conf >= 0.72 or aspect.lower() in GENERIC:
                return roberta_result

            nli_result = self._nli_classify(text, aspect, '')
            rs = roberta_result['scores']
            ns = nli_result['scores']
            ensemble = {k: 0.6 * rs.get(k, 0.0) + 0.4 * ns.get(k, 0.0)
                        for k in ('positive', 'negative', 'neutral')}
            sentiment = max(ensemble.items(), key=lambda x: x[1])[0]
            return {
                'aspect': aspect, 'sentiment': sentiment, 'confidence': ensemble[sentiment],
                'scores': ensemble, 'flagged_for_review': ensemble[sentiment] < CONFIDENCE_THRESHOLD,
                'model_used': 'ensemble:twitter-roberta+nli',
            }


class ABSAPipeline:
    def __init__(self, domain: str = 'combined', extraction_strategy: str = 'nli') -> None:
        self.domain = domain
        self.normalizer = EthiopicNormalizer()
        self.spam_filter = SpamFilter()
        self.detector = LanguageDetector()
        self.translator: Optional[Translator] = None
        # Lazy-loaded NLI pipeline shared by AspectExtractor + SentimentClassifier.
        self._shared_nli: Any = None
        self.extractor = AspectExtractor(domain=domain, strategy=extraction_strategy)
        self.classifier = SentimentClassifier()
        self._extractor_cache: dict[str, AspectExtractor] = {domain: self.extractor}

    def _ensure_shared_nli(self) -> Any:
        """Load DeBERTa-v3-large NLI once and broadcast to every consumer."""
        if self._shared_nli is None:
            self._shared_nli = hf_pipeline(
                'zero-shot-classification',
                model=MODELS['english_classifier'],
                multi_label=True,
            )
            # Push into every cached extractor and the classifier so neither
            # triggers a second `from_pretrained()` call.
            for extractor in self._extractor_cache.values():
                extractor.attach_nli_pipeline(self._shared_nli)
            self.classifier.attach_nli_pipeline(self._shared_nli)
        return self._shared_nli

    def _get_translator(self) -> Translator:
        if self.translator is None:
            self.translator = Translator()
        return self.translator

    def _resolve_domain(self, video_metadata: Optional[dict]) -> str:
        if not video_metadata:
            return self.domain
        source = (video_metadata.get('source_name', '') or '').lower()
        title = (video_metadata.get('video_title', '') or '').lower()
        search_text = f'{source} {title}'
        for keyword, domain in SOURCE_DOMAIN_MAP.items():
            if keyword in search_text:
                return domain
        return self.domain

    def _get_extractor(self, domain: str) -> AspectExtractor:
        if domain not in self._extractor_cache:
            extractor = AspectExtractor(
                domain=domain, strategy=self.extractor.strategy,
                shared_nli_pipeline=self._shared_nli,
            )
            self._extractor_cache[domain] = extractor
        return self._extractor_cache[domain]

    def run(self, comment: str, video_metadata: Optional[dict] = None) -> dict[str, Any]:
        # Load the shared NLI weights once, before either the AspectExtractor
        # or SentimentClassifier needs them.
        self._ensure_shared_nli()

        active_domain = self._resolve_domain(video_metadata)
        active_extractor = self._get_extractor(active_domain)

        norm_text = self.normalizer.normalize(comment)
        spam_result = self.spam_filter.is_spam(norm_text)
        if spam_result['is_spam']:
            return {
                'original_text': comment, 'is_spam': True,
                'spam_reason': spam_result['reason'], 'results': [],
            }

        lang_result = self.detector.detect(norm_text)
        lang = lang_result['lang']
        target_text = norm_text
        search_lang = lang

        if lang in ['orm', 'tir']:
            try:
                translation = self._get_translator().translate_to_english(norm_text, lang)
                target_text = translation['translated']
                search_lang = 'eng'
            except Exception:
                target_text = norm_text
                search_lang = lang
        elif lang in ['amh', 'amh-eng']:
            target_text = norm_text
            search_lang = lang
        else:
            target_text = norm_text
            search_lang = 'eng'

        extracted_aspects = active_extractor.extract(target_text, search_lang)
        final_results: list[dict[str, Any]] = []
        for aspect_data in extracted_aspects:
            aspect = aspect_data['aspect_category']
            target_entity = (video_metadata or {}).get('target_entity', '') or (video_metadata or {}).get('ai_target_entity', '')
            sentiment_data = self.classifier.classify(target_text, aspect, search_lang, target_entity=target_entity)
            final_results.append({
                'aspect_category': aspect,
                'aspect_term': aspect_data['aspect_term'],
                'sentiment': sentiment_data['sentiment'],
                'confidence': sentiment_data['confidence'],
                'flagged_for_review': sentiment_data['flagged_for_review'],
                'model_used': sentiment_data.get('model_used', ''),
            })
        return {
            'original_text': comment,
            'normalized_text': norm_text,
            'detected_language': lang,
            'active_domain': active_domain,
            'is_spam': False,
            'results': final_results,
        }


# ── Helpers shared with the evaluation harness ────────────────────────────────

def parse_bool(value: Any) -> bool:
    return str(value).strip().lower() in {'true', '1', 'yes'}


def normalize_sentiment(value: Any) -> str:
    v = (value or '').strip().lower()
    if v in {'positive', 'negative', 'neutral'}:
        return v
    if v == 'mixed':
        return 'mixed'
    return 'unknown'


def parse_stage_aspects(value: Any) -> set[str]:
    raw = (value or '').strip()
    if not raw or raw.lower() == 'not_applicable':
        return set()
    return {part.strip().lower() for part in raw.split('|') if part.strip()}


def majority_sentiment(results: list[dict[str, Any]]) -> str:
    sentiments = [str(r.get('sentiment', '')).strip().lower() for r in results if r.get('sentiment')]
    sentiments = [s for s in sentiments if s in {'positive', 'negative', 'neutral'}]
    if not sentiments:
        return 'unknown'
    return Counter(sentiments).most_common(1)[0][0]


def predicted_aspects(results: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for r in results:
        a = str(r.get('aspect_category', '')).strip().lower()
        if a and a not in ('general', 'general_opinion'):
            out.add(a)
    return out


_GLOBAL_PIPELINE: Optional[ABSAPipeline] = None


def get_pipeline(domain: str = 'combined', extraction_strategy: str = 'nli') -> ABSAPipeline:
    """Process-wide singleton. Reuses one ABSAPipeline so models load only once."""
    global _GLOBAL_PIPELINE
    if _GLOBAL_PIPELINE is None:
        _GLOBAL_PIPELINE = ABSAPipeline(domain=domain, extraction_strategy=extraction_strategy)
    return _GLOBAL_PIPELINE

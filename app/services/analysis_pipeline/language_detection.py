from typing import Tuple
from langdetect import DetectorFactory, detect, detect_langs, LangDetectException
import re

# langdetect is random by default; a fixed seed gives the same language for
# the same comment on every run (needed for repeatable evaluation).
DetectorFactory.seed = 0

def is_amharic_script(text: str) -> bool:
    """
    Check if a text contains Amharic characters (Ethiopic script).
    Faster and more reliable than some statistical models for mixed text.
    """
    # Ethiopic Unicode block: \u1200 - \u137F
    amharic_chars = re.findall(r'[\u1200-\u137F]', text)
    if not text.strip():
        return False
    # If 10% or more of characters are Ethiopic script, we consider it Amharic
    return (len(amharic_chars) / len(text)) > 0.1

# Frequent Amharic words as Ethiopians type them in Latin letters ("Romanized"
# Amharic). Spellings vary, so stems are matched as word prefixes. Entries are
# chosen to not collide with common English words. Extended 2026-11 from real
# comments that the first list missed (they were labelled Indonesian, Danish,
# Swahili, ... by langdetect).
ROMANIZED_AMHARIC_WORDS = {
    "betam", "geta", "getaa", "getachin", "egzabher", "egziabher", "egziabeher",
    "egzer", "amlak", "ehet", "ehete", "ehtie", "ehite", "wendime", "yene",
    "yenee", "lene", "kene", "ante", "anchi", "enante", "nw",
    "selam", "beselam", "dehna", "des", "ylale", "yilal", "yelale", "yasazinal",
    "endet", "tiru", "konjo", "gobez", "wedaj", "nebsh", "nefsh", "nefs",
    "tsega", "fikir", "yihun", "yihunilsh", "yihunlish", "ayidelem", "aydelem",
    "menew", "ere", "bezu", "hulu", "hule", "sil", "gin", "gar", "lamn",
    "lemin", "mn", "wey", "edme", "yitebik", "tref", "erft", "erfet",
    "belay", "kehulu", "honesh", "nesh", "meskin", "bertat", "marefsh",
    "alakem", "besera", "talake", "yargesh",
    # added from the 2026-11 dataset
    "nek", "neh", "nat", "nachu", "nachew", "nen", "nchi", "silh", "silish",
    "tena", "yabede", "rejem", "rejim", "edma", "edmena", "lewdu", "meriyachen",
    "beken", "gize", "semchewu", "zefen", "zefenu", "hulum", "huletu",
    "yaneferal", "yaneferale", "beso", "takaleh", "turu", "sira", "berta", "bertu",
    "akategn", "sisema", "minu", "shikor", "shikorina", "tefatega", "manem",
    "manim", "endasem", "beka", "techelalek", "ene", "enem", "eneyem", "rega",
    "bilek", "metasekew", "koy", "mendenew", "mindenew", "areku", "yazegn",
    "eyetebekn", "jegna", "jegina", "yemr", "kelbsh", "tekekelegna", "eko",
    "yeminagerew", "bezam", "dekika", "yesemahut", "almeselegnm", "anbesa",
    "anbesaw", "zeregna", "endi", "amharegna", "yastelahal", "fetu", "erasu",
    "erasun", "weshitam", "wushetam", "rasn", "rasun", "mahon", "yeshalal",
    "ande", "lege", "lij", "lijoch", "tenshe", "abat", "abatu", "abatachin",
    "mesemate", "yewetatoch", "misali", "alehu", "aleh", "alesh", "mariye",
    "bakurat", "yesetehewe", "dese", "yilale", "medane", "medhanealem",
    "hiwot", "hiwote", "yalewe", "lela", "tarik", "selamchu", "selamachu",
    "ahun", "bicha", "becha", "neger", "endih", "endezih", "yihe", "yhe", "ezih",
    "eza", "ezi", "ena", "keza", "lemn", "lemindenew", "yelem", "yelel",
    "alebet", "alew", "alu", "asteway", "tameralachu", "swedat", "bewnet",
    "bewunet", "yetemechew", "yasebishiw", "yisakalish", "tenkara", "yeredash",
    "leksohn", "yekeyere", "keyo", "gebo", "temare", "ahunes", "memker",
    "selechag", "indatakom", "wedjiyalewu", "endemasera", "misemagn", "yemesele",
    "alibem", "albem", "yihun", "mezmurish", "zemarit",
    "wendm", "wendme", "ehte", "ehtachin", "enat", "enate", "enatachin",
    "kalkidan", "fiker", "fkr", "kfr", "edachi", "mehon", "mfelgew", "yimechish",
    "yimechih", "yemiwedut", "ewedihalehu", "ewedishalehu", "konjit", "melkam",
    "aydel", "aydelm", "awo", "ishi", "eshi", "chigr", "chiger", "sewoch",
    "hager", "agerachin", "ageren", "zare", "nege", "tilant", "dimtsish",
    "dmtsish", "dimtsih", "dmtsishn", "yasikal", "yasikale", "yasikali",
    "sirra", "melktagna", "adelem", "selamish", "yibiza", "ybiza", "abo",
    "tikusat", "ymer", "yimer", "yamrbekal", "bezih", "bzu", "nektual", "yenkw",
    "yenaten", "abateh", "minim", "ayitimahum", "liyu", "kegna", "degmo",
    "yikrta", "alen", "mertye", "mirtiye", "leka", "indezhi", "nehi",
    "santaw", "gematam", "betoch", "iko", "ina", "inde", "ladegu",
    "neber", "endale", "felge", "felgo", "ayseram", "yiseral", "slku", "silku",
    "akebabi", "akababi", "yekebed",
}
# Romanized-Amharic words that are also English (or very short) words: they
# count only when the comment has at least one clearly Amharic word too, so
# "New song" stays English while "Yabede new" is Amharic.
ROMANIZED_AMHARIC_WEAK = {"new", "set", "min", "men", "lay", "ay", "bota", "gen", "ende", "ye", "le", "be"}
ROMANIZED_AMHARIC_STEMS = (
    "tebarek", "yibark", "ybark", "yimesg", "ymsg", "yemesg", "amesegn",
    "ameseg", "mezmur", "zemar", "zemen", "wedishal", "azenk", "aznk",
    "egzi", "egze", "egza", "egez", "berek", "yetadel", "metadel",
    "konjo", "jegn", "jegin", "fetar", "zefash", "zefan", "dimts", "dmts",
    "ebak", "bewun", "bewn", "ewedih", "ewedish", "wedjiyal", "yemadenk",
    "yadenk", "adenkal", "yigerm", "yegerm", "asgerm", "yasaz", "yasdes",
    "tameral", "yiley", "tiley", "yimesl", "yemitil", "yeminag", "enaten",
    "enatih", "enatish", "yasikal", "astemar", "yenegn", "endet",
    "yichil", "yichal", "yichaal", "tchel", "techel", "tichel", "yibel",
    "yibarik", "manow", "chemir",
)

# Afaan Oromo typed in Latin letters (its normal script). langdetect has no
# Oromo profile and labels it Somali, Swahili, Afrikaans, ...
OROMO_WORDS = {
    "qabda", "qabdaa", "qabdu", "qaba", "waa", "maraa", "waamaraa", "abbaa",
    "abbichuu", "abbichu", "abichu", "abichuu", "malaa", "jabaadhu", "jabaadhaa",
    "jabdu", "goota", "keenya", "keenyaa", "kee", "koo", "keessan", "namaa",
    "nama", "gurbaa", "isaa", "ishee", "keessatti", "keessa", "nuuti", "rabbiin",
    "rabbi", "biyyaa", "biyya", "akkam", "galatoomi", "galatoomaa", "baayee",
    "bareeda", "bareedduu", "bareedaa", "sirbi", "sirba", "sirbaa", "sirbituu",
    "yaa", "dhaloota", "mootummaa", "hojii", "umurii", "nuf", "nuuf", "leencaa",
    "jiraadhu", "idaamuu", "idaamuun", "oromoo", "nagaa", "jaalala", "jaalalaa",
    "jaalladhu", "dhugaa", "haati", "abbaan", "obboleessa", "intala", "ilma",
    "garaa", "gaarii", "gammachuu", "waaqayyo", "waaqni", "eebbifamaa", "eebbisu",
    "amma", "akka", "irra", "garuu", "hunda", "hundaa", "guddaa", "guddaadha",
    "jirtu", "jirta", "beekaa", "dandeettii", "tokkummaa", "fakkeenya", "adduunyaa",
    "dheeraa", "naannoo", "rakkoon", "daandii", "itti", "fufa", "sabaa",
    "saboota", "baga", "isin", "isaan", "ani", "ati", "kana", "sana", "jedhu",
    "jedhe", "dubbii", "barreessa", "kitaaba", "sitti", "siif", "nageenyaa",
    "ilaalchota", "amantiiwwan", "maddi", "kallattiin", "hojiitti", "dhiibbaa",
    "gammachisee", "yaadaa", "badhaadhina", "jabaadhuu", "hedduu", "baayyee",
    "jalalaa", "jallana", "jaalanna", "dandaasa", "kenyaa", "nagar", "sirbitii",
    "afaan", "oromotiin", "oromotin", "haayyuu", "kenna", "hojjaate", "dhuga",
    "keetii", "kabajamoo", "hojjachuf", "leenca", "qaali", "sirraa", "warama",
    "sanyii", "dubbin", "amana", "dhalotaf", "mucaa", "jaalanna",
}
OROMO_WEAK = {"fi", "si", "nu", "kan", "mala", "jira", "dha", "isa"}

# Common English words; a short Latin comment made only of these is English
# even when langdetect guesses another language ("Good job" -> Somali).
ENGLISH_COMMON = {
    "a", "an", "the", "i", "you", "u", "we", "he", "she", "it", "they", "my", "your",
    "our", "me", "us", "is", "are", "was", "be", "am", "and", "or", "but", "so", "of",
    "to", "in", "on", "for", "from", "with", "at", "this", "that", "very", "much",
    "more", "most", "all", "just", "not", "no", "yes", "good", "great", "nice",
    "best", "better", "bad", "love", "like", "lovely", "beautiful", "amazing",
    "awesome", "wow", "job", "work", "keep", "up", "go", "going", "song", "music",
    "video", "voice", "bro", "sis", "man", "girl", "boy", "king", "queen",
    "god", "bless", "blessed", "thank", "thanks", "welcome", "congrats",
    "congratulations", "happy", "proud", "hello", "hi", "number", "one",
    "excellent", "perfect", "super", "cool", "funny", "fire", "legend", "respect",
    "nature", "still", "here", "who", "what", "when", "why", "how", "where",
    "indeed", "ever", "always", "forever", "real", "true", "talented", "insightful",
    "interview", "brother", "sister", "mom", "dad", "life", "long", "live",
    "miss", "rip", "lord", "jesus", "comment", "please", "pls", "plz", "ok",
    "okay", "lol", "haha", "omg", "same", "again", "new", "first", "view",
    "views", "subscribe", "part", "guys", "baby", "dear", "sweet", "hero",
}
_LATIN_WORD_RE = re.compile(r"[a-z]+")


def _squeeze_repeats(word: str) -> str:
    # "tebarekuuuu" -> "tebareku", "betammm" -> "betam"
    return re.sub(r"(.)\1{2,}", r"\1", word)


def _latin_words(text: str) -> list[str]:
    # Apostrophes inside words are dropped ("ida'amuu" -> "idaamuu").
    t = re.sub(r"(?<=[a-z])['’`](?=[a-z])", "", text.lower())
    return [_squeeze_repeats(w) for w in _LATIN_WORD_RE.findall(t)]


def _is_amharic_word(w: str) -> bool:
    return w in ROMANIZED_AMHARIC_WORDS or w.startswith(ROMANIZED_AMHARIC_STEMS)


def _hits(words: list[str], strong, weak) -> tuple[int, int]:
    s = sum(1 for w in words if strong(w))
    wk = sum(1 for w in words if w in weak and not strong(w))
    return s, (s + wk if s else 0)


def romanized_amharic_score(text: str) -> float:
    """
    Fraction of Latin-letter words in *text* that are known Amharic words.
    Returns 0.0 when the text has no Latin words.
    """
    words = _latin_words(text)
    if not words:
        return 0.0
    _, hits = _hits(words, _is_amharic_word, ROMANIZED_AMHARIC_WEAK)
    return hits / len(words)


def _passes(n_words: int, strong: int, hits: int) -> bool:
    # Short comments need one hit; longer ones need two clear (non-weak) words
    # and three hits in total, or hits making up a quarter of the words, so an
    # English sentence with a borrowed word ("mezmur", "5 min ... des") stays English.
    if n_words <= 3:
        return hits >= 1
    return strong >= 2 and (hits >= 3 or hits / n_words >= 0.25)


def is_romanized_amharic(text: str) -> bool:
    """
    True when Latin-letter text is most likely Amharic, e.g.
    "Betam des ylale" or "Tebareki zemensh". langdetect has no Amharic
    Latin-script profile and labels these as Danish, Welsh, Indonesian, etc.
    """
    words = _latin_words(text)
    if not words:
        return False
    strong, hits = _hits(words, _is_amharic_word, ROMANIZED_AMHARIC_WEAK)
    return _passes(len(words), strong, hits)


def oromo_score(text: str) -> float:
    words = _latin_words(text)
    if not words:
        return 0.0
    _, hits = _hits(words, OROMO_WORDS.__contains__, OROMO_WEAK)
    return hits / len(words)


def is_oromo(text: str) -> bool:
    """True when Latin-letter text is most likely Afaan Oromo."""
    words = _latin_words(text)
    if not words:
        return False
    strong, hits = _hits(words, OROMO_WORDS.__contains__, OROMO_WEAK)
    return _passes(len(words), strong, hits)


def _is_plain_english(text: str) -> bool:
    """Short comment of common English words, allowing one other word (a name:
    "best Asge", "Abichu we love you")."""
    words = _latin_words(text)
    if not 0 < len(words) <= 6:
        return False
    english = sum(1 for w in words if w in ENGLISH_COMMON)
    return english >= 1 and len(words) - english <= (1 if len(words) >= 2 else 0)


def detect_language(text: str) -> Tuple[str, float]:
    """
    Detects the primary language of a comment.
    Returns (language_code, confidence_score). Amharic in Ethiopic script is
    'am'; Amharic typed in Latin letters is 'am-latn'.
    """
    if not text.strip():
        return ("unknown", 0.0)

    # First use script detection (very reliable for Amharic)
    if is_amharic_script(text):
        return ("am", 1.0)

    am_latn, oromo = is_romanized_amharic(text), is_oromo(text)
    if am_latn or oromo:
        a, o = romanized_amharic_score(text), oromo_score(text)
        if am_latn and (not oromo or a >= o):
            return ("am-latn", round(a, 2))
        return ("om", round(o, 2))

    if _is_plain_english(text):
        return ("en", 0.9)

    try:
        langs = detect_langs(text)
        # Select best guess out of detected, defaulting to top choice
        best_lang = langs[0]
        lang = best_lang.lang
        prob = best_lang.prob
        
        # If it detects 'am', it's Amharic (often written in latin script / fidels)
        # Otherwise if it detects 'en', English.
        if lang in ('en', 'am'):
            return (lang, prob)
        
        return (lang, prob)
        
    except LangDetectException:
        return ("unknown", 0.0)

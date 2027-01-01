"""CSPRNG password & passphrase generator and offline strength estimator.

Strictly uses Python's `secrets` module (never `random`) and has zero GUI imports.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import secrets
import string

AMBIGUOUS_CHARS = frozenset("0Ol1I")
SYMBOLS = "!@#$%^&*()-_=+[]{};:,.?/"

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 64
MIN_PASSPHRASE_WORDS = 4
MAX_PASSPHRASE_WORDS = 8

# Local Diceware-style English wordlist (528 distinct lowercase words, fully offline).
WORDLIST: tuple[str, ...] = (
    "acorn", "adobe", "agate", "alder", "algae", "amber", "amigo", "ample",
    "angel", "angle", "ankle", "anvil", "apart", "apple", "apron", "arbor",
    "arena", "arrow", "aspen", "atlas", "attic", "audio", "augur", "avert",
    "award", "axial", "azure", "badge", "bagel", "baker", "balsa", "banjo",
    "baron", "basil", "basin", "batch", "baton", "beach", "beard", "beast",
    "beech", "bench", "berry", "bevel", "birch", "bison", "blade", "bland",
    "blank", "blast", "blaze", "bleak", "blend", "blink", "bliss", "block",
    "bloom", "blown", "bluff", "blunt", "board", "boast", "bonus", "booth",
    "borne", "bound", "brace", "braid", "brake", "brand", "brass", "brave",
    "bread", "break", "briar", "brick", "bride", "brief", "brine", "brink",
    "brisk", "broad", "broil", "brook", "broom", "brown", "brush", "budge",
    "bugle", "build", "bulge", "bunch", "burro", "burst", "cabin", "cable",
    "cacao", "cache", "cadet", "camel", "canal", "candy", "canoe", "caper",
    "cargo", "carol", "carve", "catch", "cater", "cause", "cedar", "cello",
    "chafe", "chain", "chair", "chalk", "champ", "chant", "charm", "chart",
    "chase", "cheap", "cheek", "cheer", "chess", "chest", "chick", "chief",
    "child", "chime", "chirp", "chord", "chose", "chunk", "cider", "cigar",
    "civic", "civil", "claim", "clamp", "clasp", "clean", "clear", "cleat",
    "clerk", "click", "cliff", "climb", "cling", "cloak", "clock", "clone",
    "close", "cloth", "cloud", "clove", "clown", "coach", "coast", "cobra",
    "cocoa", "comet", "comic", "coral", "corny", "couch", "cough", "count",
    "court", "cover", "craft", "crane", "crank", "crate", "craze", "creak",
    "cream", "creed", "creek", "creep", "crest", "crisp", "croak", "croft",
    "cross", "crowd", "crown", "crude", "crumb", "crush", "crust", "cubic",
    "cumin", "curio", "curve", "cycle", "dairy", "daisy", "dance", "datum",
    "dealt", "decal", "decoy", "defer", "delta", "delve", "depot", "depth",
    "derby", "diner", "dingo", "disco", "ditch", "diver", "dizzy", "dodge",
    "doing", "donor", "doubt", "dough", "draft", "drain", "drake", "drama",
    "drape", "drawn", "dream", "dress", "drift", "drill", "drink", "drive",
    "drone", "drool", "droop", "drove", "dryer", "ducat", "dunce", "dusky",
    "dwarf", "dwell", "eager", "eagle", "early", "earth", "easel", "ebony",
    "edict", "egret", "elbow", "elder", "elect", "elide", "ember", "empty",
    "enact", "entry", "envoy", "epoch", "equal", "equip", "erase", "erode",
    "error", "ethic", "evade", "event", "exact", "exalt", "exert", "exile",
    "extra", "fable", "facet", "faint", "fairy", "faith", "fancy", "farce",
    "favor", "feast", "fence", "ferry", "fetch", "fever", "fiber", "field",
    "fiend", "fifth", "fifty", "fight", "finch", "first", "fjord", "flack",
    "flank", "flare", "flash", "flask", "fleck", "fleet", "flesh", "flick",
    "flint", "float", "flock", "flood", "floor", "flora", "floss", "flour",
    "flown", "fluke", "flume", "flute", "focal", "focus", "foggy", "folio",
    "force", "forge", "forte", "forth", "forty", "forum", "found", "foyer",
    "frame", "frank", "fraud", "fresh", "friar", "frisk", "front", "frost",
    "froth", "frown", "fruit", "fudge", "fully", "fungi", "gable", "gaily",
    "gamut", "gauge", "gavel", "gazer", "gecko", "geeky", "gemmy", "genre",
    "ghost", "giant", "giddy", "girth", "given", "glade", "gland", "glare",
    "glass", "glaze", "gleam", "glean", "glide", "glint", "gloat", "globe",
    "gloom", "gloss", "glove", "gnarl", "gnome", "gorge", "grace", "grade",
    "grain", "grand", "grant", "grape", "graph", "grasp", "grass", "grate",
    "grave", "gravy", "graze", "great", "greed", "green", "greet", "grief",
    "grill", "grime", "grind", "gripe", "groan", "groom", "grope", "group",
    "grove", "growl", "gruel", "grunt", "guard", "guava", "guide", "guild",
    "guise", "gulch", "gully", "gummy", "gusto", "habit", "halve", "handy",
    "happy", "hardy", "haste", "hatch", "haven", "hazel", "heart", "heath",
    "heave", "heavy", "hedge", "hefty", "heist", "helix", "hello", "heron",
    "hilly", "hinge", "hippo", "hitch", "hoist", "holly", "homer", "honey",
    "honor", "hooch", "hooky", "horde", "horse", "hotel", "hound", "house",
    "hovel", "hover", "humid", "humor", "humus", "hunch", "hurry", "husky",
    "hyena", "icily", "icing", "ideal", "idiom", "igloo", "image", "imbue",
    "impel", "incur", "index", "inept", "inert", "ingot", "inlet", "inner",
    "input", "inter", "intro", "ionic", "irate", "irony", "islet", "ivory",
    "jaunt", "jazzy", "jelly", "jerky", "jewel", "jiffy", "joint", "joker",
    "jolly", "joust", "judge", "juice", "juicy", "jumbo", "jumpy", "kayak",
    "kebab", "khaki", "kiosk", "knack", "knead", "kneel", "knife", "knock",
    "knoll", "koala", "krill", "label", "labor", "laden", "ladle", "lager",
    "lance", "lanky", "lapel", "lapse", "larch", "large", "larva", "laser",
    "lasso", "latch", "later", "lathe", "laurel", "layer", "leach", "leafy",
    "learn", "lease", "leash", "ledge", "leech", "lemon", "lemur", "level",
    "lever", "light", "lilac", "limbo", "limit", "linen", "liner", "links",
    "llama", "lobby", "local", "lodge", "lofty", "logic", "lotus", "lounge",
    "lover", "lower", "loyal", "lucid", "lucky", "lunar", "lunch", "lunge",
    "lupus", "lurch", "lyric", "macaw", "macho", "macro", "magic", "magma",
    "maize", "major", "maker", "mambo", "mango", "mania", "manor", "maple",
    "march", "marsh", "mason", "match", "matte", "mauve", "maxim", "mayor",
    "mealy", "medal", "media", "medic", "melon", "mercy", "merge", "merit",
    "merry", "metal", "meter", "metro", "micro", "midge", "midst", "might",
    "mimic", "mince", "minor", "minty", "mirth", "miser", "misty", "mixer",
)

_CSPRNG = secrets.SystemRandom()


@dataclass(frozen=True)
class StrengthReport:
    entropy_bits: float
    label: str


def _filter_chars(chars: str, exclude_ambiguous: bool) -> str:
    if not exclude_ambiguous:
        return chars
    return "".join(c for c in chars if c not in AMBIGUOUS_CHARS)


def generate_password(
    length: int = 20,
    use_upper: bool = True,
    use_lower: bool = True,
    use_digits: bool = True,
    use_symbols: bool = True,
    exclude_ambiguous: bool = False,
) -> str:
    """Generate a cryptographically random password with guaranteed class coverage."""
    if not (MIN_PASSWORD_LENGTH <= length <= MAX_PASSWORD_LENGTH):
        raise ValueError(
            f"Password length must be between {MIN_PASSWORD_LENGTH} and {MAX_PASSWORD_LENGTH}."
        )

    charsets: list[str] = []
    if use_upper:
        charsets.append(_filter_chars(string.ascii_uppercase, exclude_ambiguous))
    if use_lower:
        charsets.append(_filter_chars(string.ascii_lowercase, exclude_ambiguous))
    if use_digits:
        charsets.append(_filter_chars(string.digits, exclude_ambiguous))
    if use_symbols:
        charsets.append(_filter_chars(SYMBOLS, exclude_ambiguous))

    charsets = [cs for cs in charsets if cs]
    if not charsets:
        raise ValueError("At least one character class must be enabled.")

    pool = "".join(charsets)
    chars = [secrets.choice(cs) for cs in charsets]
    remaining = length - len(chars)
    chars.extend(secrets.choice(pool) for _ in range(remaining))
    _CSPRNG.shuffle(chars)
    return "".join(chars)


def generate_passphrase(
    word_count: int = 5,
    separator: str = "-",
    capitalize: bool = False,
    include_number: bool = False,
) -> str:
    """Generate a Diceware-style random passphrase using the embedded wordlist."""
    if not (MIN_PASSPHRASE_WORDS <= word_count <= MAX_PASSPHRASE_WORDS):
        raise ValueError(
            f"Word count must be between {MIN_PASSPHRASE_WORDS} and {MAX_PASSPHRASE_WORDS}."
        )

    words = [secrets.choice(WORDLIST) for _ in range(word_count)]
    if capitalize:
        words = [w.capitalize() for w in words]
    if include_number:
        idx = secrets.randbelow(len(words))
        digit = secrets.randbelow(100)
        words[idx] = f"{words[idx]}{digit}"
    return separator.join(words)


def estimate_strength(password: str) -> StrengthReport:
    """Estimate entropy bits and strength rating for a password or passphrase."""
    if not password:
        return StrengthReport(entropy_bits=0.0, label="Weak")

    pool_size = 0
    if any(c.islower() for c in password):
        pool_size += 26
    if any(c.isupper() for c in password):
        pool_size += 26
    if any(c.isdigit() for c in password):
        pool_size += 10
    if any(c in SYMBOLS or (not c.isalnum() and not c.isspace()) for c in password):
        pool_size += len(SYMBOLS)
    if any(c.isspace() for c in password):
        pool_size += 1

    pool_size = max(pool_size, 1)
    raw_entropy = len(password) * math.log2(pool_size)

    # Penalize heavily repetitive strings (e.g., "aaaaaaaaaaaa").
    unique_ratio = len(set(password)) / len(password)
    if unique_ratio < 0.5:
        raw_entropy *= max(0.25, unique_ratio * 1.5)

    entropy_bits = round(raw_entropy, 1)

    if entropy_bits < 40.0:
        label = "Weak"
    elif entropy_bits < 60.0:
        label = "Fair"
    elif entropy_bits < 80.0:
        label = "Strong"
    else:
        label = "Very Strong"

    return StrengthReport(entropy_bits=entropy_bits, label=label)

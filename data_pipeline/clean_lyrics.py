#!/usr/bin/env python3
"""
Clean a song-lyrics JSONL dataset for genre / decade prediction.

Input : JSONL, one object per line with keys
        title, artist, genre, year, original_genre, lyrics
Output: cleaned JSONL (adds a "decade" field) + a drop report.

Usage:
    python clean_lyrics.py raw.jsonl cleaned.jsonl
    python clean_lyrics.py raw.jsonl cleaned.jsonl --min-words 30 --near-dup-threshold 0.8
    python clean_lyrics.py raw.jsonl cleaned.jsonl --dropped dropped.jsonl   # inspect what was removed

Optional (better language detection):  pip install langdetect
Without it, a built-in English stop-word heuristic is used.
"""
import argparse
import collections
import hashlib
import json
import random
import re
import sys
import unicodedata
import zlib

# --------------------------------------------------------------------------
# 1. Title / version filtering
# --------------------------------------------------------------------------
# These are matched as whole words, ONLY inside "extras" of a title:
#   text in (...) or [...], or text after " - " / " – ".
# e.g. "Chaeri (Piano & Strings)" -> extras "Piano & Strings" -> dropped
#      "Live Forever"             -> no extras                 -> kept
#      "Clean"                    -> no extras                 -> kept
VERSION_MARKERS = [
    "live", "unplugged", "extended", "long version", "short version", "album version",
    "single version", "original version", "alternate", "alternative", "radio", "edit", "edited",
    "remix", "remixed", "rework", "reworked", "remaster", "remastered", "mix", "dub", "vip",
    "bootleg", "instrumental", "karaoke", "acapella", "a cappella", "backing track",
    "clean", "explicit", "censored", "uncensored", "slowed", "sped up", "speed up",
    "nightcore", "daycore", "pitch shifted", "8d audio", "cover", "tribute", "demo",
    "rough", "early version", "work in progress", "unfinished", "acoustic", "orchestral",
    "piano", "strings", "stripped", "re-recorded", "re-recording", "anniversary",
    "deluxe", "bonus", "outtake", "take \\d+", "version", "ver", "reverb", "fan remix",
    "fanmade", "snippet", "preview", "teaser", "reprise", "session", "sessions",
    "mono", "stereo", "spotify singles", "from the vault", "taylor's version",
    "remake", "reimagined", "revisited", "interpolation", "freestyle", "medley",
    "performance", "recording", "recorded", "mashup", "megamix", "cut",
]
EXTRAS_RE = re.compile(r"\b(?:" + "|".join(VERSION_MARKERS) + r")\b", re.I)

# Matched anywhere in the title (these are almost never real song names)
ANYWHERE_RE = re.compile(
    r"\b(?:karaoke|nightcore|instrumental|8d audio|sped up|slowed|megamix|mashup)\b", re.I)

# Titles that are *entirely* one of these are skits/filler, not songs
FILLER_TITLES = {"intro", "outro", "skit", "interlude", "prelude", "reprise", "untitled",
                 "track 1", "track 01", "interlude 1", "intro (skit)"}

EXTRAS_SPLIT_RE = re.compile(r"\(([^)]*)\)|\[([^\]]*)\]|\s[-–—]\s(.+)$")


def title_extras(title: str):
    out = []
    for m in EXTRAS_SPLIT_RE.finditer(title):
        out.append(next(g for g in m.groups() if g is not None))
    return out


def is_variant_title(title: str) -> bool:
    t = title.strip()
    if t.lower() in FILLER_TITLES:
        return True
    if ANYWHERE_RE.search(t):
        return True
    for extra in title_extras(t):
        # "feat. X" / "with X" extras are fine on their own
        if EXTRAS_RE.search(extra):
            return True
    return False


def base_title(title: str) -> str:
    """Title with parentheticals / suffixes / feat stripped, for grouping."""
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", title)
    t = re.split(r"\s[-–—]\s", t)[0]
    t = re.sub(r"\b(feat|ft|featuring|with)\b\.?.*$", " ", t, flags=re.I)
    return norm_text(t)


# --------------------------------------------------------------------------
# 2. Text normalisation
# --------------------------------------------------------------------------
def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).lower()
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


SECTION_TAG_RE = re.compile(r"^\s*[\[\(][^\]\)]{1,60}[\]\)]\s*$")  # [Chorus], (Verse 2)
SCRAPE_JUNK_RE = re.compile(
    r"(\d*\s*contributors?.*lyrics|you might also like|\d*embed\s*$|see .* live|get tickets|"
    r"lyrics powered by|translations?\b.*$|read more|click here)", re.I)


# ---- metadata that leaks into lyrics (album / release info / credits / "Artist - Title") ----
YEAR_RE = re.compile(r"\b(?:19[5-9]\d|20[0-2]\d)\b")
META_KEY_RE = re.compile(
    r"^\W*(?:album|artists?|title|song|track(?:\s*(?:no\.?|number)?\s*\d+)?|released?|"
    r"release\s+date|year|genre|label|producers?|produced\s+by|writers?|written\s+by|composers?|"
    r"composed\s+by|lyrics(?:\s+by)?|music(?:\s+by)?|performed\s+by|from\s+the\s+album|"
    r"recorded(?:\s+(?:in|on|at))?|catalog(?:ue)?(?:\s+(?:no\.?|number))?)\s*[:\-–—]", re.I)
RELEASE_RE = re.compile(
    r"\b(?:originally\s+)?(?:released|recorded|reissued|remastered|re-?released)\b.{0,60}"
    r"\b(?:19|20)\d{2}\b", re.I)
RELEASE_KEY_RE = re.compile(r"^\W*(?:released?|release\s+date|year)\s*[:\-–—]", re.I)
COPY_RE = re.compile(r"©|℗|\(c\)\s*\d|\bcopyright\b", re.I)
MEMORIAL_RE = re.compile(
    r"^\W*(?:r\.?i\.?p\.?(?:\s|$)|in\s+(?:loving\s+)?memory\s+of|dedicated\s+to)"
    r"|\((?:died|born|b\.|d\.)\s[^)]*\b\d{4}\b[^)]*\)", re.I)
REMASTER_RE = re.compile(r"remaster|reissue|re-?releas|deluxe|anniversary", re.I)
HEADER_HINT_RE = re.compile(r"\blyrics\b|\bby\b|\bfeat\b|\bft\b|\balbum\b|\blive\b| - |–|—|:", re.I)


def classify_meta_line(s: str, in_edge: bool, t_norm: str, a_norm: str):
    """Return (is_metadata, release_years_found_in_line)."""
    short = len(s) < 100
    release = bool(short and (RELEASE_RE.search(s) or RELEASE_KEY_RE.match(s)))
    if ((short and META_KEY_RE.match(s)) or release or (short and COPY_RE.search(s))
            or MEMORIAL_RE.search(s) or "§" in s):
        years = []
        if release and not REMASTER_RE.search(s):
            years = [int(y) for y in YEAR_RE.findall(s)]
        return True, years
    if in_edge and short:
        n = norm_text(s)
        if n and t_norm and n in (t_norm, t_norm + " lyrics"):
            return True, []
        if len(a_norm) >= 3 and a_norm in n and HEADER_HINT_RE.search(s):
            return True, []
    return False, []


def clean_lyrics(text: str, title: str = "", artist: str = "", year_mode: str = "mask"):
    """Return (cleaned_lyrics, release_years_found_in_metadata_lines)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for ln in text.split("\n"):
        s = ln.strip()
        if not s:
            lines.append("")
            continue
        if SECTION_TAG_RE.match(s):
            continue
        if SCRAPE_JUNK_RE.search(s) and len(s) < 120:
            continue
        lines.append(s)

    nonempty = [i for i, s in enumerate(lines) if s]
    edge = set(nonempty[:4]) | set(nonempty[-3:])
    t_norm, a_norm = norm_text(title), norm_text(artist)
    meta_years, kept = set(), []
    for i, s in enumerate(lines):
        if s:
            is_meta, years = classify_meta_line(s, i in edge, t_norm, a_norm)
            if is_meta:
                meta_years.update(years)
                continue
        kept.append(s)

    out = "\n".join(kept)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    if year_mode == "mask":
        out = YEAR_RE.sub("YEAR", out)  # years mentioned in the body would leak the decade label
    return out, meta_years


# --------------------------------------------------------------------------
# 3. Language detection (English only)
# --------------------------------------------------------------------------
ENGLISH_WORDS = set("""the and you your i to of in it my is that on for with be are we this but all so
just when im dont its cant got like know me he she they not what there up out if do will oh yeah
how now from have was were been would could one then than them their our us him her his who why
never ever way back down time gonna wanna cause let get go see want say tell need take make
""".split())
# words shared with Spanish/French/Portuguese/German etc. that we shouldn't rely on were left out
# ("a", "no", "en", "la", "se", "es", ...) -- "me", "he", "do", "go" can overlap a bit but are fine.

try:
    from langdetect import detect_langs, DetectorFactory
    DetectorFactory.seed = 0
    HAVE_LANGDETECT = True
except Exception:
    HAVE_LANGDETECT = False


def non_latin_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 1.0
    bad = sum(1 for c in letters if ord(c) > 0x024F)  # beyond Latin Extended-B
    return bad / len(letters)


def english_ratio(text: str) -> float:
    toks = re.findall(r"[a-z']+", text.lower().replace("'", ""))
    if not toks:
        return 0.0
    return sum(1 for t in toks if t in ENGLISH_WORDS) / len(toks)


# Distinctive romanized Korean / Japanese / Chinese words that are very unlikely in English
# lyrics. Used to catch Latin-script K/J/C songs, which langdetect often calls English.
ROMANIZED_MARKERS = set("""
saranghae saranghaeyo saranghanda neomu naneun naega neoui neol nareul neoreul neoneun jeongmal
jebal oppa eonni noona hyung babo aigoo aigo gwaenchanha geureon geunyang geurigo geuraeseo
hajiman yeogi eodiga wae mwo mwohae annyeong gomawo kamsahamnida johayo bogosipeo haengbokhae
michyeo chingu daebak nunmul haneul jinjja jjinja nuga eotteoke jigeum hamkke sumgyeo isseo
eopseo eopsseo
kimi boku watashi atashi anata daisuki aishiteru sayonara arigatou arigato sekai kokoro itsumo
zutto mada yume nani doko dakara motto kanojo shiawase tomodachi onegai daijoubu gomen gomenasai
sugoi kawaii baka hontou honto nakanaide tsuyoku hikari kaze sora namida omoide kimochi suki
xihuan nihao zaijian xiexie
""".split())


def romanized_cjk_hits(text: str):
    toks = norm_text(text).split()
    if not toks:
        return 0, 0.0
    hits = sum(1 for t in toks if t in ROMANIZED_MARKERS)
    return hits, hits / len(toks)


# --- line-level check for mixed English / romanized-foreign lyrics (e.g. K-pop) -----------
# A "foreign line" has >= 3 real words and not a single common English word in it.
NEUTRAL_TOKENS = set("oh ooh oo ah aah uh hey yeah yea ya la na da woah whoa ha hm hmm mm mmm ohh "
                     "ay aye eh yo ho woo wo".split())
LINE_ENGLISH = ENGLISH_WORDS | set("""
a an at as by or am no yes more most some any every each other another such only own same too very
can should shall may might must did does done has had having being into onto upon over under again
further once here where which while whom whose because before after above below between through
during about against off through said say says too also still even much many through around
love baby heart night day girl boy life world feel feeling eyes away long right good never always
every once come came coming going gone looking look little big high low hold hand hands mind
dream dreams light lights fire rain sun sky face lies lie lying cry crying lost found free fall
fly stay stand run running talk call called think thought thinking give gave keep kept leave left
live living need needed wait waiting where there nothing something everything anything someone
everyone people better best more less enough maybe baby ooh
""".split())


def foreign_line_stats(text: str):
    n = foreign = 0
    for ln in text.split("\n"):
        toks = [t.replace("'", "") for t in re.findall(r"[a-z']+", ln.lower())]
        toks = [t for t in toks if t and t not in NEUTRAL_TOKENS]
        if len(toks) < 3:
            continue
        n += 1
        if not any(t in LINE_ENGLISH for t in toks):
            foreign += 1
    return foreign, n


# Romanized Korean is full of "eo" / "eu" (eopseo, neoreul, tteusi, moseubi...), which are rare
# in English. Count tokens containing them, minus known English words.
EO_EU_RE = re.compile(r"eo|eu")
EO_EU_ENGLISH_EXACT = {"someone", "someones", "neon", "neons", "meow", "seoul", "eon", "eons",
                       "aeon", "aeons", "leon", "deon", "keon", "geo", "peon", "reuse", "reused",
                       "reusing", "reunion", "reunite", "reunited", "reuniting"}
EO_EU_ENGLISH_PREFIX = (
    "people", "video", "stereo", "rodeo", "theo", "leo", "george", "geogr", "geolog", "geome",
    "geopol", "geoff", "pigeon", "dungeon", "surgeon", "luncheon", "cleo", "romeo", "jeopard",
    "yeoman", "galleon", "napoleon", "chameleon", "europe", "euph", "eugen", "eulog", "euth",
    "eucal", "euchar", "neutr", "neuro", "neuron", "museum", "mausoleum", "queue", "pseudo",
    "feud", "sleuth", "deuce", "lieut", "adieu", "pneum", "leuk", "rheum", "maneuv", "preo",
    "reop", "reor", "reoc", "heurist", "neuter", "sleuth", "kleen", "oeuvre",
)


def korean_spelling_hits(text: str):
    toks = norm_text(text).split()
    if not toks:
        return 0, 0.0
    hits = 0
    for t in toks:
        if (EO_EU_RE.search(t) and t not in EO_EU_ENGLISH_EXACT
                and not t.startswith(EO_EU_ENGLISH_PREFIX)
                and not t.endswith(("eur", "eurs"))):
            hits += 1
    return hits, hits / len(toks)


# Romanized Japanese is built only from a small set of syllables (ka shi tsu chi ryo ... and a
# lone "n"), so we can spot whole romaji *lines* without a word list. English lines nearly
# always contain a token that can't be spelled this way (the, you, my, love, ...).
_MORA = (r"(?:kya|kyu|kyo|gya|gyu|gyo|sha|shu|sho|shi|cha|chu|cho|chi|tsu|nya|nyu|nyo|hya|hyu|"
         r"hyo|mya|myu|myo|rya|ryu|ryo|bya|byu|byo|pya|pyu|pyo|ja|ju|jo|ji|fu|ka|ki|ku|ke|ko|"
         r"sa|su|se|so|ta|te|to|na|ni|nu|ne|no|ha|hi|he|ho|ma|mi|mu|me|mo|ya|yu|yo|ra|ri|ru|"
         r"re|ro|wa|wo|ga|gi|gu|ge|go|za|zu|ze|zo|da|de|do|ba|bi|bu|be|bo|pa|pi|pu|pe|po|"
         r"a|i|u|e|o)")
JP_TOKEN_RE = re.compile(
    r"^(?:" + _MORA + r"|n(?![aiueoy])|(?:kk|ss|tt|pp)(?=[aiueoy]|h)|tch(?=[aiueo]))+$")
REPEAT_RE = re.compile(r"^(\w{1,3}?)\1+$")  # nanana, hahaha, dadada
# English words that happen to be spellable as romaji; they give no evidence either way.
AMBIGUOUS_EN = set("""
more here hero zero hide ride side wide same name take make wake sake game gone done none home
hope rope tape sure pure bore date hate gate mate rate bone zone tone note rare share shame shake
shape shore shine mine nine bike hike june moon soon noon sun run gun fun ten men rain main pain
gain again one tame gotta wanna gonna kinda tomato potato banana mama papa anna nina donna
""".split())


def line_is_romaji(norm_line: str) -> bool:
    toks = norm_line.split()
    if not toks:
        return False
    evidence = nonfit = 0
    for t in toks:
        if JP_TOKEN_RE.match(t):
            if len(t) >= 4 and t not in AMBIGUOUS_EN and not REPEAT_RE.match(t):
                evidence += 1
        else:
            nonfit += 1
    return evidence >= 1 and nonfit / len(toks) <= 0.25


def romaji_line_stats(text: str):
    lines = {n for n in (norm_text(l) for l in text.split("\n")) if n}
    if not lines:
        return 0, 0.0
    n = sum(1 for l in lines if line_is_romaji(l))
    return n, n / len(lines)


def language_problem(text: str, min_ratio: float, use_langdetect: bool):
    """Return None if the lyrics look English, otherwise the drop reason."""
    # 1. any meaningful amount of non-Latin script (Hangul, kana, hanzi, Cyrillic, Arabic...)
    if non_latin_ratio(text) > 0.02:
        return "non_latin_script"
    # 2. romanized Korean / Japanese / Chinese
    hits, frac = romanized_cjk_hits(text)
    if hits >= 4 and frac >= 0.02:
        return "romanized_cjk"
    k_hits, k_frac = korean_spelling_hits(text)
    if k_hits >= 5 and k_frac >= 0.03:
        return "romanized_cjk"
    j_lines, j_frac = romaji_line_stats(text)
    if j_lines >= 3 and j_frac >= 0.08:
        return "romanized_cjk"
    # 2b. mixed-language songs: a big share of lines with no common English word at all
    f_lines, n_lines = foreign_line_stats(text)
    if f_lines >= 5 and n_lines and f_lines / n_lines >= 0.25:
        return "mixed_foreign_lines"
    # 3. too few common English words (catches romanized text and other Latin-script languages)
    sample = text[:3000]
    if english_ratio(sample) < min_ratio:
        return "non_english"
    # 4. langdetect (optional, slow)
    if use_langdetect and HAVE_LANGDETECT:
        try:
            probs = {l.lang: l.prob for l in detect_langs(sample)}
            if probs.get("en", 0) < 0.80:
                return "non_english"
        except Exception:
            return "non_english"
    return None


# --------------------------------------------------------------------------
# 4. Near-duplicate lyric detection (covers / re-uploads under other titles)
# --------------------------------------------------------------------------
_PRIME = (1 << 61) - 1
NUM_PERM, BANDS = 64, 16
_rng = random.Random(1234)
_PERMS = [(_rng.randrange(1, _PRIME), _rng.randrange(0, _PRIME)) for _ in range(NUM_PERM)]


def shingles(text: str, k: int = 4):
    w = norm_text(text).split()
    if len(w) < k:
        return {" ".join(w)} if w else set()
    return {" ".join(w[i:i + k]) for i in range(len(w) - k + 1)}


def minhash(sh):
    hs = [zlib.crc32(s.encode()) for s in sh]
    return [min((a * h + b) % _PRIME for h in hs) for a, b in _PERMS]


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


# --------------------------------------------------------------------------
# 5. Main pipeline
# --------------------------------------------------------------------------
def decade_of(year: int) -> str:
    return f"{year // 10 * 10}s"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--dropped", help="write dropped rows (with reason) to this JSONL")
    ap.add_argument("--min-words", type=int, default=30)
    ap.add_argument("--max-words", type=int, default=1500)
    ap.add_argument("--min-year", type=int, default=1950)
    ap.add_argument("--max-year", type=int, default=2026)
    ap.add_argument("--near-dup-threshold", type=float, default=0.8,
                    help="Jaccard similarity (4-word shingles) above which lyrics count as duplicates; "
                         "set to 1.1 to disable near-dup removal")
    ap.add_argument("--year-mode", choices=["keep", "mask"], default="mask",
                    help="mask: replace 4-digit years (1950-2029) in lyrics with YEAR to avoid "
                         "leaking the decade label; keep: leave them")
    ap.add_argument("--strict-lang", action="store_true",
                    help="stricter English stop-word threshold (0.25)")
    ap.add_argument("--min-english-ratio", type=float, default=0.15,
                    help="min fraction of tokens that are common English words (0 disables)")
    ap.add_argument("--skip-langdetect", action="store_true",
                    help="skip the slow langdetect step (fast re-filter of already-cleaned data)")
    ap.add_argument("--keep-variant-titles", action="store_true",
                    help="skip the title keyword filter")
    args = ap.parse_args()

    min_ratio = max(args.min_english_ratio, 0.25) if args.strict_lang else args.min_english_ratio
    use_langdetect = HAVE_LANGDETECT and not args.skip_langdetect

    drops = collections.Counter()
    dropped_f = open(args.dropped, "w", encoding="utf-8") if args.dropped else None

    def drop(reason, row):
        drops[reason] += 1
        if dropped_f:
            dropped_f.write(json.dumps({"reason": reason, **row}, ensure_ascii=False) + "\n")

    # ---- pass 1: per-row filters -------------------------------------------
    kept = []
    total = 0
    with open(args.input, encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            total += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                drops["bad_json"] += 1
                continue
            if not isinstance(row, dict):
                drops["bad_json"] += 1
                continue

            title = str(row.get("title") or "").strip()
            artist = str(row.get("artist") or "").strip()
            genre = str(row.get("genre") or "").strip()
            lyrics_raw = row.get("lyrics")

            if not title or not artist:
                drop("missing_title_or_artist", row); continue
            if not genre:
                drop("missing_genre", row); continue
            try:
                year = int(str(row.get("year")).strip()[:4])
            except (TypeError, ValueError):
                drop("bad_year", row); continue
            if not (args.min_year <= year <= args.max_year):
                drop("year_out_of_range", row); continue
            if not isinstance(lyrics_raw, str) or not lyrics_raw.strip():
                drop("empty_lyrics", row); continue

            if not args.keep_variant_titles and is_variant_title(title):
                drop("variant_title", row); continue

            lyrics, meta_years = clean_lyrics(lyrics_raw, title, artist, args.year_mode)
            # header says it was released in a different year than the label -> mislabeled row
            if meta_years and min(abs(y - year) for y in meta_years) > 1:
                drop("year_mismatch", row); continue
            n_words = len(lyrics.split())
            if n_words < args.min_words:
                drop("too_short", row); continue
            if n_words > args.max_words:
                drop("too_long", row); continue

            # very low lexical diversity -> junk / placeholder text
            toks = norm_text(lyrics).split()
            if toks and len(set(toks)) / len(toks) < 0.08:
                drop("degenerate_repetition", row); continue

            reason = language_problem(lyrics, min_ratio, use_langdetect)
            if reason:
                drop(reason, row); continue

            row.update(title=title, artist=artist, genre=genre, year=year,
                       lyrics=lyrics, decade=decade_of(year))
            kept.append(row)

    # ---- pass 2: same artist + base title -> keep earliest release ----------
    kept.sort(key=lambda r: (r["year"], -len(r["lyrics"])))  # earliest year wins
    seen_song = set()
    stage = []
    for r in kept:
        key = (norm_text(r["artist"]), base_title(r["title"]))
        if key in seen_song:
            drop("dup_artist_title", r); continue
        seen_song.add(key)
        stage.append(r)

    # ---- pass 3: exact duplicate lyrics (any artist) ------------------------
    seen_hash = set()
    stage2 = []
    for r in stage:
        h = hashlib.md5(norm_text(r["lyrics"]).encode()).hexdigest()
        if h in seen_hash:
            drop("dup_lyrics_exact", r); continue
        seen_hash.add(h)
        stage2.append(r)

    # ---- pass 4: near-duplicate lyrics (covers, re-uploads) -----------------
    final = []
    if args.near_dup_threshold <= 1.0:
        buckets = [collections.defaultdict(list) for _ in range(BANDS)]
        rows_per_band = NUM_PERM // BANDS
        kept_shingles = []
        for r in stage2:
            sh = shingles(r["lyrics"])
            sig = minhash(sh)
            cand = set()
            for b in range(BANDS):
                key = tuple(sig[b * rows_per_band:(b + 1) * rows_per_band])
                cand.update(buckets[b].get(key, ()))
            if any(jaccard(sh, kept_shingles[i]) >= args.near_dup_threshold for i in cand):
                drop("dup_lyrics_near", r); continue
            idx = len(final)
            final.append(r)
            kept_shingles.append(sh)
            for b in range(BANDS):
                buckets[b][tuple(sig[b * rows_per_band:(b + 1) * rows_per_band])].append(idx)
    else:
        final = stage2

    # ---- write --------------------------------------------------------------
    with open(args.output, "w", encoding="utf-8") as out:
        for r in final:
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
    if dropped_f:
        dropped_f.close()

    # ---- report -------------------------------------------------------------
    print(f"Language detector: {'langdetect + ' if use_langdetect else ''}script/romanization/stop-word checks")
    print(f"Read {total:,} rows -> kept {len(final):,} ({len(final) / max(total, 1):.1%})\n")
    print("Dropped by reason:")
    for reason, n in drops.most_common():
        print(f"  {reason:28s} {n:,}")
    print("\nGenre distribution:")
    for g, n in collections.Counter(r["genre"] for r in final).most_common():
        print(f"  {g:28s} {n:,}")
    print("\nDecade distribution:")
    for d, n in sorted(collections.Counter(r["decade"] for r in final).items()):
        print(f"  {d:28s} {n:,}")


if __name__ == "__main__":
    sys.exit(main())

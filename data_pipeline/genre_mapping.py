
import csv
from collections import Counter

INPUT = "data/songs.csv"
OUTPUT = "data/songs_genre_filtered.csv"

def map_genre(value):
    g = (value or "").strip().casefold()
    if not g:
        return None

    # Drop Latin and Latin-derived genres to focus on English lyrics.
    latin_terms = (
        "latin", "reggaeton", "reggaetón", "cumbia", "bachata",
        "merengue", "salsa", "mariachi", "ranchera", "norteño",
        "corrid", "bossa nova", "samba", "flamenco", "vallenato",
        "tejano", "sertanejo", "forró", "bolero", "mambo",
        "tango", "axé"
    )
    if any(term in g for term in latin_terms):
        return None

    # Remove categories unlikely to be useful for lyric classification.
    excluded = {
        "classical", "instrumental", "non-music", "comedy",
        "spoken word", "interview", "audio drama", "audio documentary",
        "asmr", "field recording", "sound effects", "nature sounds",
        "birdsong", "animal sounds", "guided meditation"
    }
    if g in excluded:
        return None

    # Metal subgenres must be classified before rock.
    if any(term in g for term in (
        "metal", "deathcore", "grindcore", "djent"
    )) or g == "metal":
        return "Metal"

    # Punk stays separate, including pop punk and punk rock.
    if "punk" in g:
        return "Punk"

    # Hip hop and rap subgenres.
    if "hip hop" in g or "hip-hop" in g or "rap" in g:
        return "Hip Hop"

    # Combine R&B and soul.
    if "r&b" in g or "rhythm and blues" in g or "soul" in g:
        return "R&B / Soul"

    if "gospel" in g or g in {"spirituals", "praise & worship"}:
        return "Gospel"

    if "reggae" in g or "dancehall" in g or "rocksteady" in g \
            or "ska" == g or g == "lovers rock":
        return "Reggae"

    if "funk" in g:
        return "Funk"

    if "country" in g or g in {
        "americana", "bluegrass", "honky tonk",
        "nashville sound", "traditional country", "bakersfield sound"
    }:
        return "Country"

    if "blues" in g:
        return "Blues"

    if "jazz" in g or g in {
        "bebop", "big band", "swing", "dixieland", "ragtime"
    }:
        return "Jazz"

    if "folk" in g or g in {
        "singer-songwriter", "filk", "skiffle"
    }:
        return "Folk"

    # Electronic subgenres, including disco and dance music.
    electronic_terms = (
        "electronic", "electronica", "electro", "techno", "house",
        "trance", "dubstep", "drum and bass", "breakbeat",
        "breakcore", "idm", "edm", "synthwave",
        "chiptune", "future bass", "hardstyle", "rave",
        "downtempo", "trip hop", "vaporwave", "ebm",
        "electropop", "ambient", "disco", "dance"
    )
    if any(term in g for term in electronic_terms):
        return "Electronic"

    # All pop variants, including indie pop, become Pop.
    if "pop" in g or g in {
        "ballad", "schlager", "motown", "city pop", "synth-pop"
    }:
        return "Pop"

    # All rock variants become Rock.
    if "rock" in g or g in {
        "aor", "arena rock", "glam", "surf", "surf rock", "rockability"
    }:
        return "Rock"

    return None


counts = Counter()
excluded_counts = Counter()
total = kept = 0

with open(INPUT, encoding="utf-8-sig", newline="") as source, \
     open(OUTPUT, "w", encoding="utf-8", newline="") as target:

    reader = csv.DictReader(source)
    writer = csv.DictWriter(
        target,
        fieldnames=[
            "title", "artist", "genre", "year", "original_genre"
        ]
    )
    writer.writeheader()

    for row in reader:
        total += 1
        original = (row.get("genre") or "").strip()
        broad = map_genre(original)

        if broad is None:
            excluded_counts[original] += 1
            continue

        writer.writerow({
            "title": row.get("title", ""),
            "artist": row.get("artist", ""),
            "genre": broad,
            "year": row.get("year", ""),
            "original_genre": original
        })
        counts[broad] += 1
        kept += 1

print(f"Original rows: {total:,}")
print(f"Kept rows:     {kept:,}")
print(f"Dropped rows:  {total - kept:,}")
print(f"\nSaved to {OUTPUT}\n")

print("FINAL COUNTS BY GENRE")
for genre, count in sorted(counts.items(), key=lambda x: -x[1]):
    print(f"{genre:15} {count:>10,}")

print(f"\nTotal broad genres: {len(counts)}")

print("\nTOP EXCLUDED ORIGINAL GENRES")
for genre, count in excluded_counts.most_common(25):
    print(f"{genre or '(blank)':30} {count:>10,}")

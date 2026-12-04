import glob
import os
import pandas as pd

INPUT_FILE = "data/songs_genre_filtered.csv"
OUTPUT_DIR = "data/samples"
SAMPLE_SIZE = 75_000
BATCH_NUMBER = 10
RANDOM_SEED = 42

os.makedirs(OUTPUT_DIR, exist_ok=True)
OUTPUT_FILE = f"{OUTPUT_DIR}/songs_sample_{BATCH_NUMBER}.csv"

df = pd.read_csv(INPUT_FILE)

# Remove remixes.
df = df[~df["title"].str.contains("remix", case=False, na=False)]

# Exclude songs in previously generated batches.
previous_files = [
    f for f in glob.glob(f"{OUTPUT_DIR}/songs_sample_*.csv")
    if f != OUTPUT_FILE
]

if previous_files:
    previous = pd.concat(
        [pd.read_csv(f, usecols=["artist", "title"]) for f in previous_files],
        ignore_index=True
    ).drop_duplicates()

    previous["artist"] = previous["artist"].str.casefold().str.strip()
    previous["title"] = previous["title"].str.casefold().str.strip()
    df["artist_key"] = df["artist"].str.casefold().str.strip()
    df["title_key"] = df["title"].str.casefold().str.strip()

    df = df.merge(
        previous.assign(_previous=True),
        left_on=["artist_key", "title_key"],
        right_on=["artist", "title"],
        how="left"
    )
    df = df[df["_previous"].isna()]
    df = df.drop(columns=[
        "artist_key", "title_key", "_previous",
        "artist_y", "title_y"
    ], errors="ignore")
    df = df.rename(columns={"artist_x": "artist", "title_x": "title"})

# Sample proportionally by genre and decade.
df["decade"] = (pd.to_numeric(df["year"], errors="coerce") // 10 * 10)
valid = df.dropna(subset=["genre", "decade"])

if len(valid) == 0:
    raise ValueError("No valid songs available to sample.")

target_size = min(SAMPLE_SIZE, len(valid))
valid["_group"] = valid["genre"].astype(str) + "|" + valid["decade"].astype(str)
groups = list(valid.groupby("_group"))
allocations = {
    name: int(target_size * len(group) / len(valid))
    for name, group in groups
}

# Distribute rounding leftovers.
for name, group in sorted(groups, key=lambda x: len(x[1]) - allocations[x[0]], reverse=True):
    if sum(allocations.values()) >= target_size:
        break
    if allocations[name] < len(group):
        allocations[name] += 1

parts = []
for i, (name, group) in enumerate(groups):
    n = min(allocations[name], len(group))
    if n:
        parts.append(group.sample(n=n, random_state=RANDOM_SEED + BATCH_NUMBER + i))

sample = pd.concat(parts).drop(columns=["decade", "_group"], errors="ignore")

# Fill any shortfall from remaining eligible songs.
if len(sample) < target_size:
    remaining = valid.loc[~valid.index.isin(sample.index)]
    extra = remaining.sample(
        n=min(target_size - len(sample), len(remaining)),
        random_state=RANDOM_SEED + BATCH_NUMBER
    ).drop(columns=["decade", "_group"], errors="ignore")
    sample = pd.concat([sample, extra])

sample.to_csv(OUTPUT_FILE, index=False)

print(f"Available songs: {len(valid):,}")
print(f"Sampled songs: {len(sample):,}")
print(f"Saved to: {OUTPUT_FILE}")
print(sample["genre"].value_counts())

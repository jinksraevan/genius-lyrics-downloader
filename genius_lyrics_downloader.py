import lyricsgenius
import os
import re
import time
import threading
from pathlib import Path
from collections import defaultdict
from dotenv import load_dotenv

load_dotenv()

GENIUS_TOKEN = os.getenv("GENIUS_TOKEN")
if not GENIUS_TOKEN:
    raise ValueError("GENIUS_TOKEN is not set. Add it to your .env file.")

DEFAULT_EXCLUDED_TERMS = [
    "Remix", "Live", "Edit", "Acoustic", "Instrumental",
    "Version", "Extended", "Mix", "Stripped", "Spotify", "Rework",
]


class CancelledError(Exception):
    pass


def _check_cancel(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Download cancelled by user.")


def _cancellable_sleep(seconds, cancel_event):
    """Sleep in small increments so cancellation is responsive."""
    if cancel_event is None:
        time.sleep(seconds)
        return
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cancel_event.is_set():
            raise CancelledError("Download cancelled by user.")
        time.sleep(min(0.25, end - time.monotonic()))


def _build_genius_client(excluded_terms=None, remove_section_headers=False, sleep_time=3.0):
    genius = lyricsgenius.Genius(GENIUS_TOKEN)
    genius.sleep_time = sleep_time
    genius.timeout = 20
    genius.retries = 3
    genius.excluded_terms = excluded_terms if excluded_terms is not None else list(DEFAULT_EXCLUDED_TERMS)
    genius.remove_section_headers = remove_section_headers
    return genius


def yaml_safe(value):
    """
    Wrap a YAML value in double quotes if it contains characters that would
    break frontmatter parsing (colon, hash, leading/trailing whitespace, etc.).
    Internal double quotes are escaped.
    """
    value = str(value)
    if any(c in value for c in (':', '#', '"', "'")):
        return '"' + value.replace('"', '\\"') + '"'
    return value


def sanitize_filename(filename):
    """
    Remove or replace characters that are invalid for Windows/Obsidian filenames.
    """
    invalid_chars = r'[<>:"/\\|?*]'
    sanitized = re.sub(invalid_chars, '', filename)
    sanitized = sanitized.strip('. ')
    sanitized = re.sub(r'_+', '_', sanitized)
    if not sanitized:
        sanitized = "untitled"
    return sanitized


def extract_year_from_date(date_str):
    if not date_str:
        return ""
    match = re.match(r'(\d{4})', str(date_str))
    return match.group(1) if match else ""


def _clean_lyrics(text):
    """Strip trailing Genius artifacts like '123Embed' or 'You might also like'."""
    if not text:
        return text
    text = re.sub(r'\d*Embed$', '', text.rstrip())
    text = re.sub(r'You might also like', '', text)
    return text.rstrip()


def _build_album_filename(album_name, year):
    if year:
        filename = f"{year} - {album_name}.md"
    else:
        filename = f"{album_name}.md"
    return sanitize_filename(filename)


SINGLES_ALBUM = "Singles"


# ------------------------------------------------------------------
# Low-level Genius API helpers (replace genius.search_artist)
# ------------------------------------------------------------------

def _find_artist(genius, artist_name, cancel_event=None):
    """Search Genius and return (artist_id, display_name) for the best match."""
    _check_cancel(cancel_event)
    response = genius.search(artist_name)
    hits = response.get('hits', [])

    for hit in hits:
        result = hit.get('result', {})
        primary = result.get('primary_artist', {})
        if primary.get('name', '').lower() == artist_name.lower():
            return primary['id'], primary['name']

    if hits:
        primary = hits[0]['result']['primary_artist']
        return primary['id'], primary['name']

    return None, None


def _fetch_song_list(genius, artist_id, test_limit=0, cancel_event=None):
    """Get all song metadata for an artist (no lyrics — fast, paginated)."""
    songs = []
    page = 1
    while page is not None:
        _check_cancel(cancel_event)
        response = genius.artist_songs(artist_id, sort='title', per_page=50, page=page)
        batch = response.get('songs', [])
        if not batch:
            break
        songs.extend(batch)
        page = response.get('next_page')
        if test_limit > 0 and len(songs) >= test_limit:
            songs = songs[:test_limit]
            break
    return songs


def _fetch_full_song(genius, song_meta, remove_section_headers=False):
    """Fetch full metadata + lyrics for a single song. Returns a dict or None."""
    song_id = song_meta['id']
    song_url = song_meta.get('url', '')
    title = song_meta.get('title', 'Unknown')

    full = genius.song(song_id).get('song', {})

    lyrics = genius.lyrics(song_url=song_url)
    if not lyrics:
        return None

    lyrics = _clean_lyrics(lyrics)
    if remove_section_headers:
        lyrics = re.sub(r'\[.*?\]\n?', '', lyrics)

    album_raw = full.get('album') or {}
    if isinstance(album_raw, dict):
        album_name = album_raw.get('name') or SINGLES_ALBUM
        album_art = album_raw.get('cover_art_url', '')
    else:
        album_name = str(album_raw) if album_raw else SINGLES_ALBUM
        album_art = ''

    if album_name in ('Unknown Album', ''):
        album_name = SINGLES_ALBUM

    release_date = full.get('release_date', '') or ''
    year = extract_year_from_date(release_date)

    featured = [a.get('name', '') for a in full.get('featured_artists', []) if a.get('name')]
    producers = [a.get('name', '') for a in full.get('producer_artists', []) if a.get('name')]
    writers = [a.get('name', '') for a in full.get('writer_artists', []) if a.get('name')]
    pageviews = full.get('stats', {}).get('pageviews')

    return {
        'title': title,
        'lyrics': lyrics,
        'album_name': album_name,
        'album_art_url': album_art,
        'release_date': release_date,
        'year': year,
        'featured_artists': featured,
        'producers': producers,
        'writers': writers,
        'pageviews': pageviews,
    }


def _build_song_section(song):
    """Build a markdown section from a song dict."""
    title = song.get('title', 'Unknown')
    lyrics = song.get('lyrics', '')
    if not lyrics:
        return ""

    section = f"# {title}\n\n"

    credits_parts = []
    if song.get('featured_artists'):
        credits_parts.append(f"**Featuring:** {', '.join(song['featured_artists'])}")
    if song.get('producers'):
        credits_parts.append(f"**Produced by:** {', '.join(song['producers'])}")
    if song.get('writers'):
        credits_parts.append(f"**Written by:** {', '.join(song['writers'])}")
    if song.get('pageviews'):
        credits_parts.append(f"**Views:** {song['pageviews']:,}")

    if credits_parts:
        section += " | ".join(credits_parts) + "\n\n"

    section += f"{lyrics}\n\n"
    section += "---\n\n"
    return section


# ------------------------------------------------------------------
# Main download functions
# ------------------------------------------------------------------

def download_and_convert(
    artist_name,
    output_dir,
    test_limit=0,
    max_retries=3,
    cancel_event=None,
    excluded_terms=None,
    remove_section_headers=False,
    sleep_time=3.0,
    skip_existing=True,
):
    """
    Download artist's songs from Genius and save as album-based markdown files.
    """
    sanitized_artist = sanitize_filename(artist_name)
    artist_dir = Path(output_dir) / sanitized_artist

    if skip_existing and artist_dir.exists():
        existing_files = list(artist_dir.glob("*.md"))
        if existing_files:
            print(f"\n⏭ Skipping {artist_name} — folder already has {len(existing_files)} album file(s)")
            print(f"  📁 {artist_dir}")
            print(f"  (Uncheck 'Skip existing' to re-download)\n")
            return

    genius = _build_genius_client(excluded_terms, remove_section_headers, sleep_time)

    print(f"\n{'='*70}")
    print(f"Starting download for: {artist_name}")
    print(f"Limit: {'All songs' if test_limit == 0 else f'{test_limit} songs'}")
    print(f"{'='*70}\n")

    # Step 1: Find artist
    artist_id, artist_display = None, None
    for attempt in range(max_retries):
        try:
            _check_cancel(cancel_event)
            artist_id, artist_display = _find_artist(genius, artist_name, cancel_event)
            if artist_id:
                break
        except CancelledError:
            raise
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = 10 * (attempt + 1)
                print(f"\n⚠️  Attempt {attempt + 1} failed: {e}")
                print(f"Retrying in {wait_time} seconds... ({max_retries - attempt - 1} attempts remaining)")
                _cancellable_sleep(wait_time, cancel_event)
            else:
                print(f"\n❌ Error searching for artist '{artist_name}' after {max_retries} attempts: {e}")
                return

    if not artist_id:
        print(f"\n❌ Artist '{artist_name}' not found on Genius.")
        return

    print(f"Found: {artist_display}")

    # Step 2: Get song list (metadata only — fast)
    print("Fetching song list...")
    _check_cancel(cancel_event)
    song_metas = _fetch_song_list(genius, artist_id, test_limit, cancel_event)

    # Filter excluded terms
    excluded = genius.excluded_terms or []
    filtered = []
    for meta in song_metas:
        title = meta.get('title', '')
        if not any(term.lower() in title.lower() for term in excluded):
            filtered.append(meta)

    total = len(filtered)
    skipped_count = len(song_metas) - total
    if skipped_count > 0:
        print(f"Filtered out {skipped_count} songs (excluded terms)")
    print(f"Downloading lyrics for {total} songs...\n")

    # Step 3: Fetch lyrics + metadata per song (with cancel + progress)
    songs_data = []
    seen_titles = set()

    for i, meta in enumerate(filtered, 1):
        _check_cancel(cancel_event)
        title = meta.get('title', 'Unknown')

        if title in seen_titles:
            continue
        seen_titles.add(title)

        print(f"[{i}/{total}] {title}")

        try:
            song = _fetch_full_song(genius, meta, remove_section_headers)
            if song:
                songs_data.append(song)
            else:
                print(f"  ⚠️ No lyrics found, skipping")
        except CancelledError:
            raise
        except Exception as e:
            print(f"  ⚠️ Error: {e}")
            continue

    if not songs_data:
        print("\n❌ No songs downloaded.")
        return

    # Step 4: Group by album and write files
    albums = defaultdict(list)
    for song in songs_data:
        albums[song['album_name']].append(song)

    artist_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n📁 Saving to: {artist_dir}\n")

    successful_albums = 0
    failed_albums = 0

    for album_name, songs in albums.items():
        _check_cancel(cancel_event)
        try:
            is_singles = (album_name == SINGLES_ALBUM)
            first = songs[0]
            year = first['year']
            release_date = first['release_date']
            album_art = first['album_art_url']

            sanitized_fn = _build_album_filename(album_name, "" if is_singles else year)
            file_path = artist_dir / sanitized_fn

            content = "---\n"
            content += f"artist: {yaml_safe(artist_display)}\n"
            content += f"album: {yaml_safe(album_name)}\n"
            if is_singles:
                content += "type: singles\n"
            if release_date and not is_singles:
                content += f"release_date: {release_date}\n"
            if year and not is_singles:
                content += f"year: {year}\n"
            if album_art:
                content += f"album_art: {album_art}\n"
            content += "---\n"

            for song in songs:
                section = _build_song_section(song)
                if section:
                    content += section

            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)

            successful_albums += 1
            print(f"✓ {sanitized_fn} ({len(songs)} songs)")

        except CancelledError:
            raise
        except Exception as e:
            failed_albums += 1
            print(f"❌ Failed: {album_name} - Error: {e}")
            continue

    print(f"\n{'='*70}")
    print(f"Download Complete!")
    print(f"✓ Albums created: {successful_albums}")
    if failed_albums > 0:
        print(f"❌ Failed: {failed_albums}")
    print(f"📁 Location: {artist_dir}")
    print(f"{'='*70}\n")


def download_multiple_artists(
    artists,
    output_dir,
    test_limit=0,
    cancel_event=None,
    excluded_terms=None,
    remove_section_headers=False,
    sleep_time=3.0,
    skip_existing=True,
):
    """
    Download lyrics for multiple artists.
    """
    print(f"\n{'#'*70}")
    print(f"# BULK DOWNLOAD: {len(artists)} artists")
    print(f"{'#'*70}")

    for idx, artist in enumerate(artists, 1):
        _check_cancel(cancel_event)
        print(f"\n[Artist {idx}/{len(artists)}]")
        download_and_convert(
            artist, output_dir,
            test_limit=test_limit,
            cancel_event=cancel_event,
            excluded_terms=excluded_terms,
            remove_section_headers=remove_section_headers,
            sleep_time=sleep_time,
            skip_existing=skip_existing,
        )

        if idx < len(artists):
            _cancellable_sleep(3, cancel_event)

    print(f"\n{'#'*70}")
    print(f"# ALL DOWNLOADS COMPLETE!")
    print(f"{'#'*70}\n")


if __name__ == "__main__":
    from gui import App
    app = App()
    app.mainloop()

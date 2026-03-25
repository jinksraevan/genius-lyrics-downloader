import lyricsgenius
import os
import re
import time
from pathlib import Path
from collections import defaultdict
from dotenv import load_dotenv

load_dotenv()

GENIUS_TOKEN = os.getenv("GENIUS_TOKEN")
if not GENIUS_TOKEN:
    raise ValueError("GENIUS_TOKEN is not set. Add it to your .env file.")

# Initialize Genius client
genius = lyricsgenius.Genius(GENIUS_TOKEN)
genius.sleep_time = 3.0  # Wait 3 seconds between requests to avoid rate limiting
genius.timeout = 20  # Increase timeout to 20 seconds (default is 5)
genius.retries = 3  # Retry failed requests 3 times
genius.excluded_terms = ["Remix", "Live", "Edit", "Acoustic", "Instrumental", "Version", "Extended", "Mix", "Stripped", "Spotify", "Rework"]
genius.remove_section_headers = False  # Keep section headers like [Chorus], [Verse], etc.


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

    Args:
        filename: The original filename string

    Returns:
        A sanitized filename safe for Windows filesystems
    """
    # Invalid characters for Windows: < > : " / \ | ? *
    invalid_chars = r'[<>:"/\\|?*]'

    # Replace invalid characters with blank
    sanitized = re.sub(invalid_chars, '', filename)

    # Remove leading/trailing spaces and periods (Windows doesn't like these)
    sanitized = sanitized.strip('. ')

    # Replace multiple consecutive underscores with a single one
    sanitized = re.sub(r'_+', '_', sanitized)

    # Ensure the filename isn't empty
    if not sanitized:
        sanitized = "untitled"

    return sanitized


def extract_year_from_date(date_str):
    """
    Extract year from date string (format: YYYY-MM-DD or just YYYY).

    Args:
        date_str: Date string from Genius API

    Returns:
        Year as string, or empty string if not found
    """
    if not date_str:
        return ""

    # Try to extract year (first 4 digits)
    match = re.match(r'(\d{4})', str(date_str))
    if match:
        return match.group(1)

    return ""


def get_album_info(song):
    """
    Extract album information from a song object.

    Args:
        song: Song object from lyricsgenius

    Returns:
        Tuple of (album_name, release_date, year, album_art_url)
    """
    album = getattr(song, 'album', None)

    if album and isinstance(album, dict):
        album_name = album.get('name', 'Unknown Album')
        album_art_url = album.get('cover_art_url', '')
    else:
        album_name = str(album) if album else 'Unknown Album'
        album_art_url = ''

    # Get release_date from the Song's internal dict (it's in yyyy-mm-dd format)
    # We need to use to_dict() because release_date is not exposed as a direct attribute
    song_dict = song.to_dict()
    release_date = song_dict.get('release_date', '') or ''
    year = extract_year_from_date(release_date) if release_date else ''

    return album_name, release_date, year, album_art_url


def create_song_section(song, artist_name):
    """
    Create a markdown section for a single song (to be added to an album file).

    Args:
        song: Song object from lyricsgenius
        artist_name: Name of the artist

    Returns:
        Formatted markdown string for the song
    """
    title = getattr(song, 'title', None) or "Unknown Title"
    lyrics = getattr(song, 'lyrics', None)

    if not lyrics:
        return ""

    # Create a section for this song
    section = f"# {title}\n\n"
    section += f"{lyrics}\n\n"
    section += "---\n\n"

    return section


def download_and_convert(artist_name, output_dir, test_limit=0, max_retries=3):
    """
    Download artist's songs from Genius and save as album-based markdown files.

    Args:
        artist_name: Name of the artist to search for
        output_dir: Directory where the artist folder will be created
        test_limit: Number of songs to download (0 = all songs)
        max_retries: Number of times to retry on timeout (default: 3)
    """
    print(f"\n{'='*70}")
    print(f"Starting download for: {artist_name}")
    print(f"Limit: {'All songs' if test_limit == 0 else f'{test_limit} songs'}")
    print(f"{'='*70}\n")

    # Search for artist with retry logic
    artist = None
    for attempt in range(max_retries):
        try:
            max_songs = test_limit if test_limit > 0 else None
            artist = genius.search_artist(artist_name, max_songs=max_songs, sort="title")
            break  # Success, exit retry loop
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = 10 * (attempt + 1)  # Exponential backoff: 10s, 20s, 30s...
                print(f"\n⚠️  Attempt {attempt + 1} failed: {e}")
                print(f"Retrying in {wait_time} seconds... ({max_retries - attempt - 1} attempts remaining)")
                time.sleep(wait_time)
            else:
                print(f"\n❌ Error searching for artist '{artist_name}' after {max_retries} attempts: {e}")
                print(f"Suggestion: Try limiting the number of songs with test_limit parameter (e.g., test_limit=50)")
                return

    if not artist:
        print(f"\n❌ Artist '{artist_name}' not found on Genius.")
        return

    # Group songs by album
    albums = defaultdict(list)

    for song in artist.songs:
        album_name, release_date, year, album_art_url = get_album_info(song)
        albums[album_name].append({
            'song': song,
            'release_date': release_date,
            'year': year,
            'album_art_url': album_art_url
        })

    # Create artist directory inside the chosen output directory
    sanitized_artist = sanitize_filename(artist_name)
    artist_dir = Path(output_dir) / sanitized_artist
    artist_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n📁 Saving to: {artist_dir}\n")

    # Create one file per album
    successful_albums = 0
    failed_albums = 0

    for album_name, songs_data in albums.items():
        try:
            # Get metadata from first song in album
            first_song_data = songs_data[0]
            year = first_song_data['year']
            release_date = first_song_data['release_date']
            album_art_url = first_song_data['album_art_url']

            # Create filename: [Year] - [Album Name].md
            if year:
                filename = f"{year} - {album_name}.md"
            else:
                filename = f"{album_name}.md"

            sanitized_filename = sanitize_filename(filename)
            file_path = artist_dir / sanitized_filename

            # Build the markdown file content
            content = "---\n"
            content += f"artist: {yaml_safe(artist.name)}\n"
            content += f"album: {yaml_safe(album_name)}\n"

            if release_date:
                content += f"release_date: {release_date}\n"

            if year:
                content += f"year: {year}\n"

            if album_art_url:
                content += f"album_art: {album_art_url}\n"

            content += "---\n"

            # Add each song to the file
            for song_data in songs_data:
                song_section = create_song_section(song_data['song'], artist.name)
                if song_section:
                    content += song_section

            # Write to file
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)

            successful_albums += 1
            print(f"✓ {sanitized_filename} ({len(songs_data)} songs)")

        except Exception as e:
            failed_albums += 1
            print(f"❌ Failed: {album_name} - Error: {e}")
            continue

    # Summary
    print(f"\n{'='*70}")
    print(f"Download Complete!")
    print(f"✓ Albums created: {successful_albums}")
    if failed_albums > 0:
        print(f"❌ Failed: {failed_albums}")
    print(f"📁 Location: {artist_dir}")
    print(f"{'='*70}\n")


def download_multiple_artists(artists, output_dir, test_limit=0):
    """
    Download lyrics for multiple artists.

    Args:
        artists: List of artist names
        output_dir: Directory where artist folders will be created
        test_limit: Number of songs per artist (0 = all songs)
    """
    print(f"\n{'#'*70}")
    print(f"# BULK DOWNLOAD: {len(artists)} artists")
    print(f"{'#'*70}")

    for idx, artist in enumerate(artists, 1):
        print(f"\n[Artist {idx}/{len(artists)}]")
        download_and_convert(artist, output_dir, test_limit=test_limit)

        # Add a small delay between artists to be respectful to the API
        if idx < len(artists):
            time.sleep(3)

    print(f"\n{'#'*70}")
    print(f"# ALL DOWNLOADS COMPLETE!")
    print(f"{'#'*70}\n")


def run_cli():
    default_dir = os.getenv("OUTPUT_DIR") or str(Path.cwd())

    print("\nGenius Lyrics Downloader")
    print("=" * 40)

    raw_dir = input(f"Output directory [{default_dir}]: ").strip()
    output_dir = raw_dir if raw_dir else default_dir

    print("\nDownload mode:")
    print("  1. Single artist")
    print("  2. Multiple artists")
    while True:
        mode = input("Choice [1/2]: ").strip()
        if mode in ("1", "2"):
            break
        print("Please enter 1 or 2.")

    if mode == "1":
        artist_name = input("\nArtist name: ").strip()
        while not artist_name:
            artist_name = input("Artist name cannot be empty. Artist name: ").strip()
        artists = [artist_name]
    else:
        print("\nEnter artist names one per line. Leave a blank line when done:")
        artists = []
        while True:
            line = input("  Artist: ").strip()
            if not line:
                if artists:
                    break
                print("  Enter at least one artist.")
            else:
                artists.append(line)

    raw_limit = input("\nMax songs per artist (0 = full discography) [0]: ").strip()
    try:
        test_limit = int(raw_limit) if raw_limit else 0
        if test_limit < 0:
            test_limit = 0
    except ValueError:
        print("Invalid number, defaulting to 0 (full discography).")
        test_limit = 0

    limit_display = "All songs" if test_limit == 0 else f"{test_limit} songs"
    print("\n--- Summary ---")
    print(f"Artists : {', '.join(artists)}")
    print(f"Output  : {output_dir}")
    print(f"Limit   : {limit_display}")

    confirm = input("\nProceed? [Y/n]: ").strip().lower()
    if confirm in ("n", "no"):
        print("Cancelled.")
        return

    if len(artists) == 1:
        download_and_convert(artists[0], output_dir, test_limit=test_limit)
    else:
        download_multiple_artists(artists, output_dir, test_limit=test_limit)


if __name__ == "__main__":
    run_cli()

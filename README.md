# Genius Lyrics Downloader for Obsidian

A Python script that bulk-downloads song lyrics from Genius.com and saves them as organized markdown files with proper metadata for use in Obsidian vaults.

## Features

- 📁 **Album-based organization** - Groups songs by album into single markdown files
- 🎵 **YAML frontmatter** - Includes metadata (artist, album, release date, year, album art)
- 🔄 **Automatic retry logic** - Handles API timeouts and connection issues with exponential backoff
- 🚫 **Smart filtering** - Excludes remixes, live versions, edits, and other variations
- 🎨 **Section headers** - Preserves song structure markers like [Chorus], [Verse], etc.
- 💾 **Windows-safe filenames** - Sanitizes special characters for cross-platform compatibility
- 📊 **Bulk download** - Process multiple artists in a single run

## Installation

### Prerequisites

- Python 3.7+
- A Genius API token (free)

### Setup

1. **Install the required library:**
   ```bash
   pip install lyricsgenius
   ```

2. **Get your Genius API token:**
   - Go to https://genius.com/api-clients
   - Sign up or log in
   - Create a new API client
   - Copy your "Client Access Token"

3. **Configure the script:**
   - Open `genius_lyrics_downloader.py`
   - Replace the `GENIUS_TOKEN` value with your token:
     ```python
     GENIUS_TOKEN = "your_token_here"
     ```

## Usage

### Basic Usage

Download a single artist's discography:

```python
download_and_convert("Portugal. The Man", test_limit=0)
```

### Test Mode

Download only a few songs to test:

```python
download_and_convert("Glass Animals", test_limit=10)
```

### Bulk Download

Download multiple artists:

```python
artists_list = [
    "Portugal. The Man",
    "Alt-J",
    "Glass Animals"
]
download_multiple_artists(artists_list, test_limit=0)
```

### Running the Script

```bash
python genius_lyrics_downloader.py
```

Files will be saved in a folder named after the artist in your current directory.

## Output Structure

```
[Artist Name]/
├── 2006 - Waiter "You Vultures!".md
├── 2007 - Church Mouth.md
├── 2008 - Censored Colors.md
└── 2017 - Woodstock.md
```

### Example File Format

**Filename:** `2017 - Woodstock.md`

```markdown
---
artist: Portugal. The Man
album: Woodstock
release_date: 2017-03-02
year: 2017
album_art: https://images.genius.com/...
---

# Feel It Still

[Verse 1]
Can't keep my hands to myself
Think I'll dust 'em off, put 'em back up on the shelf

[Chorus]
...

---

# Live in the Moment

[Verse 1]
...
```

## Configuration

You can customize the script behavior by modifying these settings:

```python
genius.sleep_time = 3.0          # Seconds between API requests
genius.timeout = 20              # Request timeout in seconds
genius.retries = 3               # Number of retries for failed requests
genius.excluded_terms = [        # Filter out these song types
    "Remix", "Live", "Edit",
    "Acoustic", "Instrumental",
    "Version", "Extended",
    "Mix", "Stripped", "Spotify"
]
genius.remove_section_headers = False  # Keep [Chorus], [Verse] markers
```

## Troubleshooting

### Connection Errors

If you get `Remote end closed connection without response`:
- Try using `test_limit` to download in smaller batches
- Increase `genius.sleep_time` to reduce API load
- Wait a few minutes and retry

### Missing Release Dates

Some albums on Genius don't have complete metadata. The script will:
- Create filenames without year if unavailable (e.g., `Unknown Album.md`)
- Omit the `release_date` field from YAML if not found

### Rate Limiting

The script includes built-in rate limiting protection:
- 3-second delay between song requests
- Exponential backoff retry (10s, 20s, 30s)
- 3 automatic retries on connection failures

## Planned Features (v2.0)

The following improvements are planned for future versions:

### 1. Incremental Updates
- Skip existing album files to avoid re-downloading
- `--update` mode to fetch only new releases
- Smart diff detection for updated lyrics

### 3. Enhanced Metadata
- Genius popularity/pageview stats
- Producer and songwriter credits
- Featured artist information
- Album type classification (studio, EP, single, compilation)
- Dataview-friendly tags for Obsidian queries

### 4. Better Singles Handling
- Dedicated folder for standalone singles
- De-duplication for songs appearing on multiple albums
- Compilation album detection

### 6. Configuration File
- External `config.yaml` for settings
- Keep API token out of source code
- Artist-specific configurations
- Custom excluded terms per artist

### 8. Logging & Reporting
- Detailed log files with download history
- Summary reports (X albums, Y songs downloaded)
- Track missing metadata and failed downloads
- Export download statistics

## Contributing

Contributions are welcome! Feel free to:
- Report bugs
- Suggest features
- Submit pull requests

## License

MIT License - feel free to use and modify as needed.

## Acknowledgments

- Built with [LyricsGenius](https://github.com/johnwmillr/LyricsGenius) by John W. Miller
- Lyrics data from [Genius.com](https://genius.com)

## Disclaimer

This tool is for personal use only. Please respect Genius.com's Terms of Service and rate limits. Do not use this tool to scrape large amounts of data for commercial purposes.

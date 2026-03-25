import sys
import os
import re
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from dotenv import load_dotenv

load_dotenv()

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

DEFAULT_EXCLUDED = "Remix,Live,Edit,Acoustic,Instrumental,Version,Extended,Mix,Stripped,Spotify,Rework"


class _StreamToLog:
    """Redirects print() output from the download engine into the GUI log box."""

    encoding = "utf-8"
    errors = "replace"

    def __init__(self, callback):
        self.callback = callback

    def write(self, text):
        if text and text.strip():
            self.callback(text.rstrip("\n"))

    def flush(self):
        pass

    def isatty(self):
        return False


class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Genius Lyrics Downloader")
        self.geometry("700x720")
        self.minsize(580, 600)
        self.resizable(True, True)

        self._cancel_event = None
        self._settings_visible = False

        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)

        row = 0

        # -- Title ---------------------------------------------------
        ctk.CTkLabel(
            self,
            text="Genius Lyrics Downloader",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).grid(row=row, column=0, padx=24, pady=(20, 4), sticky="w")
        row += 1

        ctk.CTkLabel(
            self,
            text="Download lyrics from Genius and save them as Obsidian markdown files.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        ).grid(row=row, column=0, padx=24, pady=(0, 16), sticky="w")
        row += 1

        # -- Output directory ----------------------------------------
        dir_frame = ctk.CTkFrame(self, fg_color="transparent")
        dir_frame.grid(row=row, column=0, padx=24, pady=(0, 12), sticky="ew")
        dir_frame.grid_columnconfigure(0, weight=1)
        row += 1

        ctk.CTkLabel(dir_frame, text="Output Directory", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4),
        )

        default_dir = os.getenv("OUTPUT_DIR") or str(Path.home())
        self.entry_dir = ctk.CTkEntry(dir_frame, placeholder_text="Select output folder...")
        self.entry_dir.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.entry_dir.insert(0, default_dir)

        ctk.CTkButton(dir_frame, text="Browse", width=90, command=self._browse_dir).grid(
            row=1, column=1,
        )

        # -- Artists -------------------------------------------------
        artists_frame = ctk.CTkFrame(self, fg_color="transparent")
        artists_frame.grid(row=row, column=0, padx=24, pady=(0, 12), sticky="ew")
        artists_frame.grid_columnconfigure(0, weight=1)
        row += 1

        ctk.CTkLabel(artists_frame, text="Artists", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w",
        )
        ctk.CTkLabel(artists_frame, text="One per line", font=ctk.CTkFont(size=11), text_color="gray").grid(
            row=0, column=1, sticky="e",
        )

        self.textbox_artists = ctk.CTkTextbox(artists_frame, height=100, wrap="none")
        self.textbox_artists.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        # -- Song limit ----------------------------------------------
        limit_frame = ctk.CTkFrame(self, fg_color="transparent")
        limit_frame.grid(row=row, column=0, padx=24, pady=(0, 8), sticky="ew")
        row += 1

        ctk.CTkLabel(limit_frame, text="Max songs per artist", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w",
        )
        self.entry_limit = ctk.CTkEntry(limit_frame, width=64, placeholder_text="0")
        self.entry_limit.grid(row=0, column=1, padx=(12, 8))
        self.entry_limit.insert(0, "0")
        ctk.CTkLabel(limit_frame, text="(0 = full discography)", font=ctk.CTkFont(size=11), text_color="gray").grid(
            row=0, column=2, sticky="w",
        )

        # -- Settings toggle -----------------------------------------
        self._settings_row = row
        self.btn_settings_toggle = ctk.CTkButton(
            self,
            text="▸ Settings",
            font=ctk.CTkFont(size=13),
            fg_color="transparent",
            text_color="gray",
            hover=False,
            anchor="w",
            command=self._toggle_settings,
        )
        self.btn_settings_toggle.grid(row=row, column=0, padx=24, pady=(0, 0), sticky="w")
        row += 1

        # -- Settings panel (hidden by default) ----------------------
        self.settings_frame = ctk.CTkFrame(self)
        self._settings_content_row = row
        row += 1
        self._build_settings_panel()

        # -- Buttons -------------------------------------------------
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=row, column=0, padx=24, pady=(8, 12), sticky="ew")
        btn_frame.grid_columnconfigure(0, weight=1)
        btn_frame.grid_columnconfigure(1, weight=1)
        self._btn_row = row
        row += 1

        self.btn_download = ctk.CTkButton(
            btn_frame,
            text="Download",
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_download,
        )
        self.btn_download.grid(row=0, column=0, columnspan=2, sticky="ew")

        self.btn_cancel = ctk.CTkButton(
            btn_frame,
            text="Cancel",
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#b33",
            hover_color="#922",
            command=self._cancel_download,
        )

        # -- Progress ------------------------------------------------
        progress_frame = ctk.CTkFrame(self, fg_color="transparent")
        progress_frame.grid(row=row, column=0, padx=24, pady=(0, 8), sticky="ew")
        progress_frame.grid_columnconfigure(0, weight=1)
        row += 1

        self.progress_label = ctk.CTkLabel(
            progress_frame, text="", font=ctk.CTkFont(size=12), text_color="gray",
        )
        self.progress_label.grid(row=0, column=0, sticky="w")

        self.progress_bar = ctk.CTkProgressBar(progress_frame)
        self.progress_bar.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.progress_bar.set(0)

        # -- Log -----------------------------------------------------
        log_frame = ctk.CTkFrame(self, fg_color="transparent")
        log_frame.grid(row=row, column=0, padx=24, pady=(0, 20), sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(row, weight=1)
        row += 1

        log_header = ctk.CTkFrame(log_frame, fg_color="transparent")
        log_header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        log_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(log_header, text="Log", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w",
        )
        ctk.CTkButton(
            log_header, text="Clear", width=60, height=24,
            fg_color="transparent", border_width=1,
            font=ctk.CTkFont(size=11), command=self._clear_log,
        ).grid(row=0, column=1, sticky="e")

        self.log_box = ctk.CTkTextbox(
            log_frame, state="disabled", wrap="none",
            font=ctk.CTkFont(family="Consolas", size=11),
        )
        self.log_box.grid(row=1, column=0, sticky="nsew")

    def _build_settings_panel(self):
        self.settings_frame.grid_columnconfigure(0, weight=1)

        # Excluded terms
        ctk.CTkLabel(self.settings_frame, text="Excluded Terms", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 0),
        )
        ctk.CTkLabel(
            self.settings_frame, text="One per line",
            font=ctk.CTkFont(size=11), text_color="gray",
        ).grid(row=0, column=1, sticky="e", padx=12, pady=(12, 0))

        env_terms = os.getenv("EXCLUDED_TERMS", DEFAULT_EXCLUDED)
        terms_list = [t.strip() for t in env_terms.split(",") if t.strip()]

        self.textbox_excluded = ctk.CTkTextbox(self.settings_frame, height=90, wrap="none")
        self.textbox_excluded.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(4, 8))
        self.textbox_excluded.insert("1.0", "\n".join(terms_list))

        # Bottom options row
        opts = ctk.CTkFrame(self.settings_frame, fg_color="transparent")
        opts.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=(0, 12))

        # Skip existing checkbox
        self.var_skip_existing = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            opts,
            text="Skip existing album files (incremental update)",
            variable=self.var_skip_existing,
            font=ctk.CTkFont(size=12),
        ).grid(row=0, column=0, sticky="w")

        # Remove section headers checkbox
        env_remove = os.getenv("REMOVE_SECTION_HEADERS", "false").lower() == "true"
        self.var_remove_headers = ctk.BooleanVar(value=env_remove)
        ctk.CTkCheckBox(
            opts,
            text="Remove section headers ([Chorus], [Verse], ...)",
            variable=self.var_remove_headers,
            font=ctk.CTkFont(size=12),
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))

        # API delay
        delay_frame = ctk.CTkFrame(opts, fg_color="transparent")
        delay_frame.grid(row=2, column=0, sticky="w", pady=(8, 0))

        ctk.CTkLabel(delay_frame, text="API delay", font=ctk.CTkFont(size=12)).grid(row=0, column=0, sticky="w")

        env_sleep = os.getenv("SLEEP_TIME", "3.0")
        self.entry_sleep = ctk.CTkEntry(delay_frame, width=50, placeholder_text="3.0")
        self.entry_sleep.grid(row=0, column=1, padx=(8, 4))
        self.entry_sleep.insert(0, env_sleep)

        ctk.CTkLabel(delay_frame, text="seconds between requests", font=ctk.CTkFont(size=11), text_color="gray").grid(
            row=0, column=2, sticky="w",
        )

    # ------------------------------------------------------------------
    # Settings toggle
    # ------------------------------------------------------------------

    def _toggle_settings(self):
        if self._settings_visible:
            self.settings_frame.grid_forget()
            self.btn_settings_toggle.configure(text="▸ Settings")
            self._settings_visible = False
        else:
            self.settings_frame.grid(
                row=self._settings_content_row, column=0,
                padx=24, pady=(0, 8), sticky="ew",
            )
            self.btn_settings_toggle.configure(text="▾ Settings")
            self._settings_visible = True

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------

    def _browse_dir(self):
        folder = filedialog.askdirectory(
            title="Select output folder",
            initialdir=self.entry_dir.get() or str(Path.home()),
        )
        if folder:
            self.entry_dir.delete(0, "end")
            self.entry_dir.insert(0, folder)

    def _read_settings(self):
        raw_terms = self.textbox_excluded.get("1.0", "end").strip()
        excluded = [t.strip() for t in raw_terms.splitlines() if t.strip()]

        remove_headers = self.var_remove_headers.get()
        skip_existing = self.var_skip_existing.get()

        raw_sleep = self.entry_sleep.get().strip()
        try:
            sleep_time = float(raw_sleep) if raw_sleep else 3.0
            if sleep_time < 0:
                sleep_time = 3.0
        except ValueError:
            sleep_time = 3.0

        return excluded, remove_headers, sleep_time, skip_existing

    def _start_download(self):
        output_dir = self.entry_dir.get().strip()
        if not output_dir:
            self._log("ERROR: Please set an output directory.")
            return

        raw_artists = self.textbox_artists.get("1.0", "end").strip()
        artists = [a.strip() for a in raw_artists.splitlines() if a.strip()]
        if not artists:
            self._log("ERROR: Please enter at least one artist.")
            return

        raw_limit = self.entry_limit.get().strip()
        try:
            limit = int(raw_limit) if raw_limit else 0
            if limit < 0:
                limit = 0
        except ValueError:
            self._log("ERROR: Song limit must be a number. Defaulting to 0.")
            limit = 0

        excluded, remove_headers, sleep_time, skip_existing = self._read_settings()

        limit_display = "full discography" if limit == 0 else f"{limit} songs"
        self._log(f"Artists : {', '.join(artists)}")
        self._log(f"Output  : {output_dir}")
        self._log(f"Limit   : {limit_display}")
        if skip_existing:
            self._log("Mode    : incremental (skipping existing files)")
        self._log("-" * 50)

        self._cancel_event = threading.Event()
        self._reset_progress()
        self._show_cancel_button()

        thread = threading.Thread(
            target=self._run_download,
            args=(artists, output_dir, limit, excluded, remove_headers, sleep_time, skip_existing),
            daemon=True,
        )
        thread.start()

    def _cancel_download(self):
        if self._cancel_event is not None:
            self._cancel_event.set()
            self._log("Cancelling... (finishing current step)")

    def _run_download(self, artists, output_dir, limit, excluded, remove_headers, sleep_time, skip_existing):
        import genius_lyrics_downloader as engine

        old_stdout = sys.stdout
        sys.stdout = _StreamToLog(self._log)
        try:
            kwargs = dict(
                test_limit=limit,
                cancel_event=self._cancel_event,
                excluded_terms=excluded,
                remove_section_headers=remove_headers,
                sleep_time=sleep_time,
                skip_existing=skip_existing,
            )
            if len(artists) == 1:
                engine.download_and_convert(artists[0], output_dir, **kwargs)
            else:
                engine.download_multiple_artists(artists, output_dir, **kwargs)
        except engine.CancelledError:
            self._log("Download cancelled.")
        except Exception as e:
            self._log(f"ERROR: {e}")
        finally:
            sys.stdout = old_stdout
            self.after(0, self._on_download_done)

    def _on_download_done(self):
        self._cancel_event = None
        self._show_download_button()
        self.progress_bar.set(1)
        self.progress_label.configure(text="Complete")
        self._log("=" * 50)
        self._log("Done.")

    def _show_cancel_button(self):
        self.btn_download.grid_forget()
        self.btn_cancel.grid(row=0, column=0, columnspan=2, sticky="ew")

    def _show_download_button(self):
        self.btn_cancel.grid_forget()
        self.btn_download.grid(row=0, column=0, columnspan=2, sticky="ew")

    def _update_progress(self, current, total, label):
        """Update the progress bar and label (must run on main thread)."""
        fraction = current / total if total > 0 else 0
        self.progress_bar.set(fraction)
        self.progress_label.configure(text=f"{label}  ({current}/{total})")

    def _reset_progress(self):
        self.progress_bar.set(0)
        self.progress_label.configure(text="")

    _RE_SONG = re.compile(r'^\[(\d+)/(\d+)\]\s+(.+)')
    _RE_ARTIST = re.compile(r'^\[Artist\s+(\d+)/(\d+)\]')

    def _log(self, text):
        """Append a line to the log box and update progress bar (thread-safe)."""
        def _append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", text + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

            m = self._RE_SONG.match(text)
            if m:
                cur, tot, title = int(m.group(1)), int(m.group(2)), m.group(3)
                self._update_progress(cur, tot, title)
                return

            m = self._RE_ARTIST.match(text)
            if m:
                cur, tot = int(m.group(1)), int(m.group(2))
                self._update_progress(cur, tot, f"Artist {cur}/{tot}")

        self.after(0, _append)

    def _clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")


if __name__ == "__main__":
    app = App()
    app.mainloop()

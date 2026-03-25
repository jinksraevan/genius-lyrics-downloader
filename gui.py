import sys
import os
import threading
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from dotenv import load_dotenv

load_dotenv()

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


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
        self.geometry("680x620")
        self.minsize(560, 520)
        self.resizable(True, True)

        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)  # log area expands

        # Title
        title = ctk.CTkLabel(
            self,
            text="Genius Lyrics Downloader",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        title.grid(row=0, column=0, padx=24, pady=(20, 4), sticky="w")

        subtitle = ctk.CTkLabel(
            self,
            text="Download lyrics from Genius and save them as Obsidian markdown files.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        subtitle.grid(row=1, column=0, padx=24, pady=(0, 16), sticky="w")

        # Output directory
        dir_frame = ctk.CTkFrame(self, fg_color="transparent")
        dir_frame.grid(row=2, column=0, padx=24, pady=(0, 12), sticky="ew")
        dir_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(dir_frame, text="Output Directory", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4)
        )

        default_dir = os.getenv("OUTPUT_DIR") or str(Path.home())
        self.entry_dir = ctk.CTkEntry(dir_frame, placeholder_text="Select output folder...")
        self.entry_dir.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        self.entry_dir.insert(0, default_dir)

        ctk.CTkButton(dir_frame, text="Browse", width=90, command=self._browse_dir).grid(
            row=1, column=1
        )

        # Artists
        artists_frame = ctk.CTkFrame(self, fg_color="transparent")
        artists_frame.grid(row=3, column=0, padx=24, pady=(0, 12), sticky="ew")
        artists_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            artists_frame,
            text="Artists",
            font=ctk.CTkFont(weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            artists_frame,
            text="One per line",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        ).grid(row=0, column=1, sticky="e")

        self.textbox_artists = ctk.CTkTextbox(artists_frame, height=110, wrap="none")
        self.textbox_artists.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        # Song limit
        limit_frame = ctk.CTkFrame(self, fg_color="transparent")
        limit_frame.grid(row=4, column=0, padx=24, pady=(0, 12), sticky="ew")
        limit_frame.grid_columnconfigure(1, weight=0)

        ctk.CTkLabel(limit_frame, text="Max songs per artist", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w"
        )

        self.entry_limit = ctk.CTkEntry(limit_frame, width=64, placeholder_text="0")
        self.entry_limit.grid(row=0, column=1, padx=(12, 8))
        self.entry_limit.insert(0, "0")

        ctk.CTkLabel(
            limit_frame,
            text="(0 = full discography)",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        ).grid(row=0, column=2, sticky="w")

        # Download button
        self.btn_download = ctk.CTkButton(
            self,
            text="Download",
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self._start_download,
        )
        self.btn_download.grid(row=5, column=0, padx=24, pady=(0, 12), sticky="ew")

        # Log
        log_frame = ctk.CTkFrame(self, fg_color="transparent")
        log_frame.grid(row=6, column=0, padx=24, pady=(0, 20), sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(6, weight=1)

        log_header = ctk.CTkFrame(log_frame, fg_color="transparent")
        log_header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        log_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(log_header, text="Log", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, sticky="w"
        )

        self.btn_clear = ctk.CTkButton(
            log_header,
            text="Clear",
            width=60,
            height=24,
            fg_color="transparent",
            border_width=1,
            font=ctk.CTkFont(size=11),
            command=self._clear_log,
        )
        self.btn_clear.grid(row=0, column=1, sticky="e")

        self.log_box = ctk.CTkTextbox(
            log_frame,
            state="disabled",
            wrap="none",
            font=ctk.CTkFont(family="Consolas", size=11),
        )
        self.log_box.grid(row=1, column=0, sticky="nsew")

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

        limit_display = "full discography" if limit == 0 else f"{limit} songs"
        self._log(f"Artists : {', '.join(artists)}")
        self._log(f"Output  : {output_dir}")
        self._log(f"Limit   : {limit_display}")
        self._log("-" * 50)

        self.btn_download.configure(state="disabled", text="Downloading...")

        thread = threading.Thread(
            target=self._run_download,
            args=(artists, output_dir, limit),
            daemon=True,
        )
        thread.start()

    def _run_download(self, artists, output_dir, limit):
        import genius_lyrics_downloader as engine

        old_stdout = sys.stdout
        sys.stdout = _StreamToLog(self._log)
        try:
            if len(artists) == 1:
                engine.download_and_convert(artists[0], output_dir, test_limit=limit)
            else:
                engine.download_multiple_artists(artists, output_dir, test_limit=limit)
        except Exception as e:
            self._log(f"ERROR: {e}")
        finally:
            sys.stdout = old_stdout
            self.after(0, self._on_download_done)

    def _on_download_done(self):
        self.btn_download.configure(state="normal", text="Download")
        self._log("=" * 50)
        self._log("Done.")

    def _log(self, text):
        """Append a line to the log box (thread-safe)."""
        def _append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", text + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.after(0, _append)

    def _clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")


if __name__ == "__main__":
    app = App()
    app.mainloop()

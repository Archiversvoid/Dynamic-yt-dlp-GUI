## Dynamic 1.3.1
### What's new
- Playlist support on **Home**: playlist card (name, total length, count badge, Playlist container), right-click to select titles, a quality per title, "Download all in this quality / bitrate" with a dropdown that shows size estimates, a one-time hint toast with a Dismiss button, and a skeleton loader shaped like the card.
- Playlist support in **TrimLoad**: Playlist container beside the timeline, count badge on the player, one video open at a time, a trim and a quality remembered per video, trimmed rows highlighted in the sidebar colour, and a download that gives each video its own start, end and quality.
- Playlists download as **one item** in the Downloads tab, into a folder named after the playlist (`Name (1)`, `Name (2)` … when the folder exists), with a count badge on the thumbnail and a `done/total` counter.
- Failure reasons on the card (`Finished - 1 failed (reason)` / `All N failed - reason`) and `logs/playlist.log`.
- Audio playlists open on Audio with the Video switch faded out, as on a normal link.
- `src/core`: `playlist.py`, `playlist_fetch.py`, `playlist_dl.py`. `src/ui`: `components/playlist_widgets.py`, `mixins/playlist_home.py`, `trim/playlist.py`.
- Toasts can carry a button and stay until used (`show_toast(..., action_text, on_action, persistent)`).
- `icons/playlist.png` is used for the playlist icon.

### Changed
- Playlist links are read as a quick list (titles, lengths, links) plus one full look at the first video; the rest are looked at only when needed.
- SoundCloud sets whose list has no titles: the first 40 tracks are looked up in parallel; the others are named from their links.
- Playlist rows are re-styled only when their look changes; moving trim handles only updates the size estimate.
- Opening another video in TrimLoad shows "Loading..." in the video feed (the video surface is hidden meanwhile); videos opened in the last 20 minutes are remembered and reopen at once.
- Format choice for playlist videos is a complete expression that always includes audio and falls back to the closest quality (`@…` expressions are passed to yt-dlp as they are).
- TrimLoad's playlist badge is gray with 30% transparency; Home's and the Downloads card's badge stay black. Badges show text only, centred, and only the corner in the thumbnail's corner is rounded.

### Fixed
- A playlist video downloaded without sound was reported as finished: every finished video is now checked, and one without sound is deleted and fetched again once.
- A quality that a video doesn't have (for example 144p) made its download fail; the closest quality is used instead.
- Audio downloads without a known bitrate failed; they now use 192 kbps.
- YouTube Music playlists were labelled "YouTube" (name and icon) on Home and in Downloads.
- Badge text turned black in the light theme; it is now white in every theme.
- Removed the hover text on playlist titles.
- The Downloads counter stayed at `0/N` while the next video was being looked up; the card now updates between videos.

### Notes
- A playlist that was downloading when Dynamic was closed can't be resumed afterwards.
- A video link that also carries `&list=…` is still treated as a single video; only playlist pages are playlists.

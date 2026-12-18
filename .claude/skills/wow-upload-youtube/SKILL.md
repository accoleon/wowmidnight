---
name: wow-upload-youtube
description: Upload a recorded video to the user's YouTube channel (@accoleon) with tools/youtube-upload - title and description in the channel's own style, public/unlisted/private, verified after processing. Use when asked to upload, publish or post a video to YouTube.
---

# Uploading a video to YouTube

`tools/youtube-upload/youtube-upload` talks to the YouTube Data API v3 with an OAuth refresh token; no
browser. Its README holds the one-time setup and the credentials file (`~/.config/youtube.env`, mode 0600:
`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN_<HANDLE>`). Never print or copy those
values anywhere.

## Steps

1. `youtube-upload whoami --channel @accoleon` - the token answers and names the channel. A
   `token refresh failed` means the token expired (the OAuth app is in Testing: 7 days): the user re-runs
   `youtube-upload auth --channel @accoleon` (over SSH: `ssh -L 8765:localhost:8765` first, then the printed URL
   in a local browser, picking the accoleon channel).
2. `youtube-upload videos --channel @accoleon --limit 5` - read the existing titles and descriptions and write
   the new ones in the same voice: a short title in the series' wording ("Naive bots, ..."), a first-person
   description of what ran and who the human was, a `Problems:` list of what went wrong on screen, and the
   closing line about TrinityCore master and the bots framework. State only facts the run's evidence shows
   (its run-end row: pulls, deaths, wipes, seconds).
3. The take has passed `tools/take/take check` (`take run` runs it). Look at 3-4 of its stills before it goes
   public: no test overlay, nothing private on screen.
4. `youtube-upload upload <take.mp4> --channel @accoleon --title "..." --description-file desc.txt
   --visibility public --category 22` (22 is the channel's category, People & Blogs) - `--dry-run` first prints
   the exact request. The tool refuses a token bound to another channel, waits for processing and exits 2
   unless the stored visibility, title and description equal the request.
5. Report the URL, the visibility and the processing state (`youtube-upload status <id> --channel @accoleon`).

A public upload is visible to everyone at once: upload only what the user asked to publish, public unless
they name another visibility (`unlisted`, `private`).

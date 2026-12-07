# youtube-upload

Uploads recorded videos to a YouTube channel through the official YouTube Data API v3 (OAuth, no browser
automation). A `uv` script; see [`docs/python-tooling.md`](../../docs/python-tooling.md).

```
youtube-upload auth --client-secret PATH --channel @handle
youtube-upload whoami --channel @handle
youtube-upload upload FILE --channel @handle --title T (--description D | --description-file F)
    [--visibility public|unlisted|private] [--category 20] [--tags a,b] [--made-for-kids yes|no] [--dry-run]
youtube-upload status VIDEO_ID --channel @handle
youtube-upload videos --channel @handle [--limit N] [--json]
```

`upload` calls `channels.list mine=true` first and refuses unless the token's channel `customUrl` matches
`--channel` (case-insensitive), so a token bound to another channel never receives the upload. It always sends
`privacyStatus` (default `private`), waits for processing, then checks that the stored visibility, title and
description equal the request; a difference exits 2. Errors print `youtube-upload: <reason>` and exit 2.

## One-time setup

1. In the Google Cloud console, create a project.
2. Enable "YouTube Data API v3" for it (APIs & Services, Library).
3. Open Google Auth Platform (the OAuth consent screen) and set it up: user type External, an app name, a
   support email.
4. Add the two scopes `https://www.googleapis.com/auth/youtube.upload` and
   `https://www.googleapis.com/auth/youtube.readonly`.
5. Add your Google account as a test user.
6. Publish the app (Audience, Publish app, In production). In Testing mode refresh tokens expire after 7
   days. An unverified production app shows a "Google hasn't verified this app" warning; the owner can click
   through it (Advanced, then continue).
7. Create the client: Clients, Create client, application type Desktop app. Download the JSON.
8. Run `tools/youtube-upload/youtube-upload auth --client-secret ~/Downloads/client_secret_....json --channel @accoleon`.
   The tool prints a URL and opens the browser; on the consent screen pick the accoleon channel. It
   refuses and stores nothing if the authorised channel's handle differs.

Console menu names change; if a label differs, look for the same step under the Google Auth Platform pages.

## Where things live

The refresh token is `~/.config/wow-youtube-upload/token-<handle>.json` (mode 0600, directory 0700); the
client secret is copied beside it as `client_secret.json` (0600). Deleting the token revokes nothing: revoke
the app's access at https://myaccount.google.com/permissions.

## Quota

`videos.insert` has its own Video Uploads bucket (default 100 uploads per day); `channels.list`,
`videos.list` and `playlistItems.list` cost 1 unit each from the 10,000 per day default. A quota error is
named as such.

## Tests

`tools/youtube-upload/tests/selftest.sh`: offline, fake service objects, temp `HOME`, no network.

# youtube-upload

Uploads recorded videos to a YouTube channel through the official YouTube Data API v3 (OAuth, no browser
automation). A `uv` script; see [`docs/python-tooling.md`](../../docs/python-tooling.md).

```
youtube-upload auth --channel @handle [--client-secret PATH] [--port 8765]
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

1. In the Google Cloud console, signed in as the Google account that owns the channel, create a project.
2. Enable "YouTube Data API v3" for it (APIs & Services, Library).
3. Google Auth Platform, Get started: an app name, a support email, audience External, a contact email.
4. Audience: add the Google account as a test user.
5. Clients, Create client, application type Desktop app. The secret is shown once: put the client id and
   secret in the credentials file (below) as `YOUTUBE_CLIENT_ID` and `YOUTUBE_CLIENT_SECRET`, or pass the
   downloaded JSON once with `auth --client-secret`.
6. `tools/youtube-upload/youtube-upload auth --channel @accoleon`. It prints a consent URL and waits on
   `localhost:8765` for the redirect. Over SSH, forward the port first (`ssh -L 8765:localhost:8765 <host>`)
   and open the URL in a local browser. On the consent screen pick the channel, not the personal account;
   the tool refuses and stores nothing if the authorised channel's handle differs.

While the app's publishing status is Testing, Google expires the refresh token after 7 days: run `auth`
again when a command reports `token refresh failed`. Publishing the app (Audience, Publish app) needs the
Branding page's app-domain fields (a home page, a privacy-policy link, an authorized domain); an unverified
production app shows a "Google hasn't verified this app" warning the owner clicks through, and its refresh
token does not expire on that schedule.

Console menu names change; if a label differs, look for the same step under the Google Auth Platform pages.

## Where things live

`~/.config/youtube.env` (`YOUTUBE_ENV` overrides the path), mode 0600, `KEY=value` lines:
`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, and one `YOUTUBE_REFRESH_TOKEN_<HANDLE>` per authorised
channel (`auth` writes it and keeps the file's other lines). The tool never prints a secret. Deleting a token
revokes nothing: revoke the app's access at https://myaccount.google.com/permissions.

## Quota

`videos.insert` has its own Video Uploads bucket (default 100 uploads per day); `channels.list`,
`videos.list` and `playlistItems.list` cost 1 unit each from the 10,000 per day default. A quota error is
named as such.

## Tests

`tools/youtube-upload/tests/selftest.sh`: offline, fake service objects, temp `HOME` (its own credentials file), no network.

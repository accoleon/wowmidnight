"""Offline tests for tools/youtube-upload/youtube-upload: fake service objects, temp HOME, no network."""

import hashlib
import importlib.machinery
import importlib.util
import json
import stat
from pathlib import Path
from unittest import mock

import click
import pytest
from click.testing import CliRunner

TOOL = Path(__file__).resolve().parent.parent / "youtube-upload"


@pytest.fixture(scope="module")
def yu():
    loader = importlib.machinery.SourceFileLoader("youtube_upload_tool", str(TOOL))
    spec = importlib.util.spec_from_loader("youtube_upload_tool", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("RUNTIME_ROOT", str(tmp_path / "runtime"))
    return tmp_path


class Call:
    def __init__(self, result, log, name):
        self.result, self.log, self.name = result, log, name

    def __call__(self, **kw):
        self.log.append((self.name, kw))
        return self

    def execute(self):
        r = self.result
        return r.pop(0) if isinstance(r, list) else r


class FakeService:
    """service.channels().list(...).execute() and friends, recording every call."""

    def __init__(self, channel="@accoleon", videos=None):
        self.log = []
        self.channel_result = {"items": [{"id": "UC1", "snippet": {"title": "T", "customUrl": channel}}]}
        self.video_results = videos if videos is not None else []
        self.insert_calls = []

    def channels(self):
        return mock.Mock(list=Call(self.channel_result, self.log, "channels.list"))

    def videos(self):
        return mock.Mock(list=Call(self.video_results, self.log, "videos.list"), insert=self.insert)

    def insert(self, **kw):
        self.insert_calls.append(kw)
        req = mock.Mock()
        req.next_chunk.return_value = (None, {"id": "VID1"})
        return req


def good_video(body, privacy=None):
    return {
        "id": "VID1",
        "snippet": dict(body["snippet"]),
        "status": {"privacyStatus": privacy or body["status"]["privacyStatus"], "uploadStatus": "processed"},
        "processingDetails": {"processingStatus": "succeeded"},
    }


def test_normalize_handle(yu):
    assert yu.normalize_handle("@AccoLeon") == "@accoleon"
    assert yu.normalize_handle("accoleon") == "@accoleon"
    for bad in ("", "@", "a b", "a/b"):
        with pytest.raises(yu.ToolError):
            yu.normalize_handle(bad)


def test_handles_match_case_insensitive_and_distinct(yu):
    assert yu.handles_match("@Accoleon", "@accoleon")
    assert yu.handles_match("@accoleon", "ACCOLEON")
    assert not yu.handles_match("@kevinxu379", "@accoleon")
    assert not yu.handles_match("", "@accoleon")
    assert not yu.handles_match(None, "@accoleon")


def test_env_path_and_token_key(yu, home, monkeypatch):
    monkeypatch.delenv("YOUTUBE_ENV", raising=False)
    assert yu.env_path() == home / ".config/youtube.env"
    assert yu.token_key("@AccoLeon") == "YOUTUBE_REFRESH_TOKEN_ACCOLEON"
    assert yu.token_key("kevin-xu.379") == "YOUTUBE_REFRESH_TOKEN_KEVIN_XU_379"


def test_write_env_keeps_other_lines_and_mode(yu, home, monkeypatch):
    monkeypatch.delenv("YOUTUBE_ENV", raising=False)
    p = yu.env_path()
    p.parent.mkdir(parents=True)
    p.write_text("# comment\nYOUTUBE_CLIENT_ID=abc\nOTHER=1\n")
    yu.write_env({"YOUTUBE_CLIENT_ID": "xyz", "YOUTUBE_REFRESH_TOKEN_ACCOLEON": "r1"})
    assert p.read_text() == "# comment\nYOUTUBE_CLIENT_ID=xyz\nOTHER=1\nYOUTUBE_REFRESH_TOKEN_ACCOLEON=r1\n"
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert yu.read_env()["YOUTUBE_REFRESH_TOKEN_ACCOLEON"] == "r1"


def test_missing_client_says_where(yu, home, monkeypatch):
    monkeypatch.delenv("YOUTUBE_ENV", raising=False)
    with pytest.raises(yu.ToolError, match="YOUTUBE_CLIENT_ID"):
        yu.load_credentials("@accoleon")


def test_missing_token_says_run_auth(yu, home, monkeypatch):
    monkeypatch.delenv("YOUTUBE_ENV", raising=False)
    yu.write_env({"YOUTUBE_CLIENT_ID": "id", "YOUTUBE_CLIENT_SECRET": "s"})
    with pytest.raises(yu.ToolError, match="run `youtube-upload auth"):
        yu.load_credentials("@accoleon")


def test_validate_metadata(yu):
    yu.validate_metadata("t" * 100, "d", ["a"])
    yu.validate_metadata("t", "é" * 2500, [])
    with pytest.raises(yu.ToolError, match="101"):
        yu.validate_metadata("t" * 101, "d", [])
    with pytest.raises(yu.ToolError, match="5001"):
        yu.validate_metadata("t", "é" * 2500 + "x", [])
    with pytest.raises(yu.ToolError, match="title"):
        yu.validate_metadata("a<b", "d", [])
    with pytest.raises(yu.ToolError, match="description"):
        yu.validate_metadata("t", "a>b", [])
    with pytest.raises(yu.ToolError, match="empty"):
        yu.validate_metadata("  ", "d", [])


def test_build_body_exact(yu):
    body = yu.build_body("Title", "Desc", "private", "20", ["a", "b"], "no")
    assert body == {
        "snippet": {"title": "Title", "description": "Desc", "categoryId": "20", "tags": ["a", "b"]},
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
    }
    body = yu.build_body("T", "D", "unlisted", "22", [], "yes")
    assert "tags" not in body["snippet"]
    assert body["status"] == {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": True}


def test_parse_tags(yu):
    assert yu.parse_tags(" a, b ,,c") == ["a", "b", "c"]
    assert yu.parse_tags("") == []


def run_upload(yu, home, service, args):
    with mock.patch.object(yu, "get_service", return_value=service):
        return CliRunner().invoke(yu.cli, args, standalone_mode=False)


def media(tmp_path):
    f = tmp_path / "v.mkv"
    f.write_bytes(b"x" * 10)
    return str(f)


def test_dry_run_prints_body_and_sends_nothing(yu, home, tmp_path):
    svc = FakeService()
    r = run_upload(yu, home, svc, ["upload", media(tmp_path), "--channel", "@Accoleon", "--title", "T",
                                   "--description", "D", "--dry-run"])
    assert r.exit_code == 0, r.output
    assert '"privacyStatus": "private"' in r.output
    assert '"categoryId": "20"' in r.output
    assert svc.insert_calls == []
    assert [n for n, _ in svc.log] == ["channels.list"]
    assert svc.log[0][1] == {"part": "snippet", "mine": True}


def test_upload_refuses_wrong_channel(yu, home, tmp_path):
    svc = FakeService(channel="@kevinxu379")
    r = run_upload(yu, home, svc, ["upload", media(tmp_path), "--channel", "@accoleon", "--title", "T",
                                   "--description", "D"])
    assert isinstance(r.exception, yu.ToolError)
    assert "kevinxu379" in str(r.exception)
    assert svc.insert_calls == []


def test_upload_usage_errors(yu, home, tmp_path):
    svc = FakeService()
    base = ["upload", media(tmp_path), "--channel", "@accoleon", "--title", "T"]
    r = run_upload(yu, home, svc, base)
    assert isinstance(r.exception, click.UsageError) and "exactly one" in str(r.exception)
    r = run_upload(yu, home, svc, base + ["--description", "D", "--visibility", "everyone"])
    assert isinstance(r.exception, click.UsageError)
    r = run_upload(yu, home, svc, base + ["--description", "D", "--category", "gaming"])
    assert isinstance(r.exception, click.UsageError)
    assert svc.log == []


def test_upload_sends_body_and_verifies(yu, home, tmp_path):
    svc = FakeService()
    desc = tmp_path / "d.txt"
    desc.write_text("line1\nline2")
    body = yu.build_body("My title", "line1\nline2", "unlisted", "20", ["x"], "no")
    svc.video_results = [{"items": [good_video(body)]}]
    with mock.patch.object(yu, "MediaFileUpload") as mfu:
        r = run_upload(yu, home, svc, ["upload", media(tmp_path), "--channel", "@accoleon", "--title",
                                       "My title", "--description-file", str(desc), "--visibility", "unlisted",
                                       "--tags", "x"])
    assert r.exit_code == 0, (r.output, r.exception)
    assert len(svc.insert_calls) == 1
    sent = svc.insert_calls[0]
    assert sent["part"] == "snippet,status"
    assert sent["body"] == body
    assert mfu.call_args.kwargs == {"chunksize": 64 * 1024 * 1024, "resumable": True}
    assert "https://www.youtube.com/watch?v=VID1" in r.output
    assert "verified" in r.output
    entry = json.loads((home / "runtime" / "youtube" / "uploads.jsonl").read_text())
    assert entry["video_id"] == "VID1"
    assert entry["path"] == str(Path(media(tmp_path)).resolve())
    assert entry["sha256"] == hashlib.sha256(b"x" * 10).hexdigest()
    assert entry["time"].endswith("Z")


def test_upload_default_visibility_is_private_and_always_sent(yu, home, tmp_path):
    svc = FakeService()
    body = yu.build_body("T", "D", "private", "20", [], "no")
    svc.video_results = [{"items": [good_video(body)]}]
    with mock.patch.object(yu, "MediaFileUpload"):
        r = run_upload(yu, home, svc, ["upload", media(tmp_path), "--channel", "@accoleon", "--title", "T",
                                       "--description", "D"])
    assert r.exit_code == 0, (r.output, r.exception)
    assert svc.insert_calls[0]["body"]["status"]["privacyStatus"] == "private"


def test_upload_visibility_mismatch_fails(yu, home, tmp_path):
    svc = FakeService()
    body = yu.build_body("T", "D", "public", "20", [], "no")
    svc.video_results = [{"items": [good_video(body, privacy="private")]}]
    with mock.patch.object(yu, "MediaFileUpload"):
        r = run_upload(yu, home, svc, ["upload", media(tmp_path), "--channel", "@accoleon", "--title", "T",
                                       "--description", "D", "--visibility", "public"])
    assert isinstance(r.exception, yu.ToolError)
    assert "set visibility 'private', requested 'public'" in str(r.exception)
    assert not (home / "runtime" / "youtube" / "uploads.jsonl").exists()


def test_verify_round_trip_and_processing(yu):
    body = yu.build_body("T", "D", "private", "20", [], "no")
    v = good_video(body)
    assert yu.verify_upload(v, body) == []
    v["snippet"]["description"] = "D "
    assert yu.verify_upload(v, body) == []  # YouTube drops trailing whitespace
    v["snippet"]["description"] = "D changed"
    assert any("description" in p for p in yu.verify_upload(v, body))
    v = good_video(body)
    v["processingDetails"]["processingStatus"] = "failed"
    assert any("processing" in p for p in yu.verify_upload(v, body))


def test_wait_processed_polls_then_returns(yu):
    body = yu.build_body("T", "D", "private", "20", [], "no")
    pending = good_video(body)
    pending["processingDetails"] = {"processingStatus": "processing"}
    svc = FakeService(videos=[{"items": [pending]}, {"items": [good_video(body)]}])
    with mock.patch.object(yu.time, "sleep") as sl:
        v = yu.wait_processed(svc, "VID1")
    assert v["processingDetails"]["processingStatus"] == "succeeded"
    assert sl.call_count == 1


def test_http_reason_names_quota(yu):
    from googleapiclient.errors import HttpError

    content = json.dumps({"error": {"message": "over", "errors": [{"reason": "quotaExceeded"}]}}).encode()
    e = HttpError(mock.Mock(status=403, reason="Forbidden"), content)
    assert yu.http_reason(e).startswith("quota exceeded")
    e = HttpError(mock.Mock(status=500, reason="x"), b"not json")
    assert yu.http_reason(e).startswith("YouTube API error 500")


def test_videos_lists_uploads_playlist(yu, home):
    svc = FakeService()
    calls = []

    def channels():
        return mock.Mock(list=lambda **kw: mock.Mock(execute=lambda: (
            calls.append(("channels", kw)) or
            {"items": [{"id": "UC1", "snippet": {"title": "T", "customUrl": "@accoleon"},
                        "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})))

    svc.channels = channels
    svc.playlistItems = lambda: mock.Mock(list=lambda **kw: mock.Mock(execute=lambda: (
        calls.append(("playlist", kw)) or {"items": [{"contentDetails": {"videoId": "a"}}]})))
    svc.videos = lambda: mock.Mock(list=lambda **kw: mock.Mock(execute=lambda: (
        calls.append(("videos", kw)) or {"items": [{"id": "a", "snippet": {"title": "t", "description": "d",
                                                                         "categoryId": "20"},
                                                    "status": {"privacyStatus": "private"}}]})))
    r = run_upload(yu, home, svc, ["videos", "--channel", "@accoleon", "--json", "--limit", "5"])
    assert r.exit_code == 0, (r.output, r.exception)
    rows = json.loads(r.output.split("\n", 1)[1]) if r.output.startswith("channel") else json.loads(r.output)
    assert rows[0]["privacy"] == "private" and rows[0]["url"].endswith("?v=a")
    assert ("playlist", {"part": "contentDetails", "playlistId": "UU1", "maxResults": 5, "pageToken": None}) in calls


def test_main_maps_errors_to_exit_2(yu, home, capsys, monkeypatch):
    monkeypatch.setattr(yu.sys, "argv", ["youtube-upload", "whoami", "--channel", "@accoleon"])
    assert yu.main() == 2
    assert "youtube.env" in capsys.readouterr().err

"""pageload - the one page loader of the recon tools (tools/spawn-recon, tools/dungeon-recon).

A page loads with a plain HTTP fetch first (`User-Agent: Mozilla/5.0`, nothing else sent; redirects followed). A
page the fetch cannot read - a refusal or a bot challenge - and a tabbed page whose panes only a browser renders
(Wowhead's guide markup) load in headless Firefox (`/usr/bin/firefox`, driven over its built-in WebDriver BiDi on
a free local port) with its own profile under `$RUNTIME_ROOT/cache/firefox-profile`, never the user's. `--headed`
shows the same Firefox so the user can pass a challenge by hand; the profile keeps the clearance. Nothing hides
the browser: no stealth, no faked fingerprint, Firefox's own user agent. A page neither path can read is a
PageError. Loads (fetch or browser) are at least PACE_SECONDS apart.

`load(url)` returns the page; `load(url, tabs=True)` also returns the text of every tab pane (ARIA
`role="tabpanel"`; hidden panes are read from the DOM, an empty one is clicked open; user comments left out),
labelled by its tab name path (`Dungeon Journal / Nalorakk / Abilities`), plus the page outside the panes under
"". `sections_html` / `split_sections` store and read that sectioned form as one HTML text, so the tools'
existing HTML caches keep it; an older cache entry (a plain page) splits to None.

websockets (the BiDi client) is imported when Firefox starts: the parsing helpers and the tools' offline tests
need only the standard library. Usage from tools/<dir>/<tool>:

    sys.path.insert(0, str(ROOT / "tools" / "lib"))
    import pageload
"""

import atexit
import html as htmllib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main_checkout():
    """The main checkout: a linked worktree lives under <main>/.claude/worktrees/."""
    parts = ROOT.parts
    if ".claude" in parts and "worktrees" in parts:
        return Path(*parts[: parts.index(".claude")])
    return ROOT


RUNTIME_ROOT = Path(os.environ.get("RUNTIME_ROOT") or main_checkout().parent / "wowmidnight-runtime")
PROFILE_DIR = RUNTIME_ROOT / "cache" / "firefox-profile"
FIREFOX = Path("/usr/bin/firefox")
USER_AGENT = "Mozilla/5.0"  # the plain fetch: a short agent; CloudFront refuses a full browser string from it
PACE_SECONDS = 1.5         # the least time between two loads, whichever tool asks
FETCH_TIMEOUT = 30
NAV_TIMEOUT = 90           # s for a browser navigation to complete
RENDER_SECONDS = 15        # the most time spent waiting for a browser DOM to settle
CHALLENGE_SECONDS = 300    # --headed: how long the user has to pass a challenge in the window
AUTO_CHALLENGE_SECONDS = 20  # how long a challenge page's own script gets to clear it (AWS WAF's does in ~1 s)

CHALLENGE_TITLES = ("just a moment", "attention required", "please wait", "verify you are human",
                    "checking your browser")
CHALLENGE_MARKERS = ("cf-challenge", "cf_chl_opt", "/cdn-cgi/challenge-platform", "challenges.cloudflare.com",
                     "awswafcookiedomainlist", "gokuprops")
# A plain page whose tab panes a browser renders: ARIA panes, or Wowhead's guide markup `[tab name=...]`.
TABS_NEED_BROWSER = re.compile(r'role="tabpanel"|\[tab name=')


class PageError(Exception):
    """A page that could not be read. kind: challenge (a bot check answered), refused (an HTTP error that is not
    a 404), unreachable (network, timeout) or browser (Firefox, websockets or the profile)."""

    def __init__(self, kind, url, detail):
        super().__init__("%s: %s" % (url, detail))
        self.kind, self.url, self.detail = kind, url, detail

    @property
    def hint(self):
        """What the user can do about it in the browser ("" when nothing)."""
        if self.kind == "challenge":
            return "run with --headed to pass it by hand in Firefox (the profile keeps the clearance)"
        if self.kind == "refused":
            return "run with --headed to try a visible Firefox"
        return ""


@dataclass
class Page:
    url: str                      # the final URL after redirects
    status: int                   # the main document's HTTP status (0 when unknown)
    title: str
    html: str                     # the page (a fetch's body, or the browser's DOM); "" for a 404/410
    sections: list = field(default_factory=list)   # [(tab path, html)], tabs=True on a page with tab panes
    via: str = "fetch"            # fetch | firefox

    @property
    def missing(self):
        return self.status in (404, 410)


# ---------------------------------------------------------------------------
# Classification (standard library; tested offline)
# ---------------------------------------------------------------------------

def challenge_marker(status, title, html, headers=None):
    """The reason a page is a bot challenge, else None. The page markers count only on an error status or a
    short page: a normal page may embed a challenge widget script."""
    t = (title or "").strip().lower()
    for c in CHALLENGE_TITLES:
        if t.startswith(c):
            return 'title "%s"' % title.strip()
    waf = (headers or {}).get("x-amzn-waf-action", "")
    if waf in ("challenge", "captcha"):
        return "AWS WAF %s" % waf
    if status in (403, 429, 503) or len(html or "") < 20000:
        low = (html or "")[:200000].lower()
        for m in CHALLENGE_MARKERS:
            if m in low:
                return "marker %s" % m
    return None


def refusal(status, title, html, headers=None):
    """A description of an HTTP refusal (an error status that is not 404/410), else None."""
    if status < 400 or status in (404, 410):
        return None
    who = ""
    server = (headers or {}).get("server", "").lower()
    low = (html or "")[:20000].lower()
    if "cloudfront" in server or "generated by cloudfront" in low:
        who = ", CloudFront"
        m = re.search(r"(?i)request blocked", html or "")
        if m:
            who += " 'Request blocked'"
    elif "cloudflare" in server:
        who = ", Cloudflare"
    return "HTTP %d%s%s" % (status, who, (": " + title.strip()) if title and title.strip() else "")


# ---------------------------------------------------------------------------
# The sectioned form: one HTML text, a comment before each tab's pane
# ---------------------------------------------------------------------------

SECTIONS_HEAD = "<!-- pageload sections -->"
_SECTION_RX = re.compile(r"<!-- pageload-tab: (.*?) -->")


def sections_html(sections):
    """[(tab path, html)] -> one HTML text that split_sections reads back."""
    out = [SECTIONS_HEAD]
    for name, body in sections:
        out.append("<!-- pageload-tab: %s -->" % htmllib.escape(name.replace("--", "- -"), quote=False))
        out.append(body)
    return "\n".join(out) + "\n"


def split_sections(text):
    """The sectioned form -> [(tab path, html)]; None for a plain page (an older cache entry)."""
    if not text.startswith(SECTIONS_HEAD):
        return None
    parts = _SECTION_RX.split(text[len(SECTIONS_HEAD):])
    return [(htmllib.unescape(parts[i]), parts[i + 1].strip("\n")) for i in range(1, len(parts) - 1, 2)]


# ---------------------------------------------------------------------------
# Tab panes (the browser's DOM)
# ---------------------------------------------------------------------------

# Every role="tabpanel" in document order with its tab name path and its own HTML (nested panes removed: they
# are their own sections), and the page outside the panes. A pane's tab is the element its aria-labelledby
# names, else the [role=tab] whose aria-controls / data-href points at it, else the n-th [role=tab] beside the
# pane's group. An empty pane with a tab is clicked open once (a lazy pane). User comments (Wowhead's
# #user-comments container and its panes) are left out.
COMMENTS_SELECTOR = "#user-comments, #comments"
TABS_JS = r"""
async () => {
  const skip = '""" + COMMENTS_SELECTOR + r"""';
  const panes = [...document.querySelectorAll('[role="tabpanel"]')].filter(p => !p.closest(skip));
  if (!panes.length) return null;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const text = el => (el.textContent || '').replace(/\s+/g, ' ').trim();
  const outer = el => el.parentElement ? el.parentElement.closest('[role="tabpanel"]') : null;
  const esc = s => (window.CSS && CSS.escape) ? CSS.escape(s) : s.replace(/["\\]/g, '\\$&');
  const tabOf = p => {
    const lb = p.getAttribute('aria-labelledby');
    if (lb) {
      const els = lb.split(/\s+/).map(i => document.getElementById(i)).filter(Boolean);
      if (els.length && els.map(text).join(' ')) return [els.map(text).join(' '), els[0]];
    }
    if (p.id) {
      const sels = ['[role="tab"][aria-controls="' + esc(p.id) + '"]',
                    '[role="tab"][data-href="#' + esc(p.id.replace(/^tab-/, '')) + '"]',
                    'a[href="#' + esc(p.id) + '"]'];
      for (const s of sels) {
        const t = document.querySelector(s);
        if (t && text(t)) return [text(t), t];
      }
    }
    const group = [...p.parentElement.children].filter(e => e.getAttribute('role') === 'tabpanel');
    const idx = group.indexOf(p);
    const out = outer(p);
    for (let a = p.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      const tabs = [...a.querySelectorAll('[role="tab"]')].filter(t => t.closest('[role="tabpanel"]') === out
                                                                       && text(t));
      if (tabs.length) {
        if (tabs.length === group.length) return [text(tabs[idx]), tabs[idx]];
        break;
      }
    }
    return ['tab ' + (idx + 1), null];
  };
  const own = p => {
    const c = p.cloneNode(true);
    c.querySelectorAll('[role="tabpanel"], script, style, noscript').forEach(e => e.remove());
    return c;
  };
  const names = new Map();
  const tabs = new Map();
  for (const p of panes) {
    const [n, t] = tabOf(p);
    names.set(p, n);
    tabs.set(p, t);
  }
  const path = p => {
    const out = [];
    for (let q = p; q; q = outer(q)) out.unshift(names.get(q));
    return out.join(' / ');
  };
  const sections = [];
  const rest = document.body.cloneNode(true);
  rest.querySelectorAll('[role="tabpanel"], script, style, noscript, ' + skip).forEach(e => e.remove());
  sections.push(['', rest.innerHTML]);
  for (const p of panes) {
    let c = own(p);
    if (!text(c) && tabs.get(p)) {
      tabs.get(p).click();
      await sleep(800);
      c = own(p);
    }
    sections.push([path(p), c.innerHTML]);
  }
  return sections;
}
"""


# ---------------------------------------------------------------------------
# The plain fetch
# ---------------------------------------------------------------------------

_TITLE_RX = re.compile(r"(?is)<title\b[^>]*>(.*?)</title>")


def html_title(body):
    m = _TITLE_RX.search(body[:200000])
    return htmllib.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""


def plain_fetch(url):
    """(status, final url, {header: value}, text) of a plain GET; an HTTP error is a status, not an exception."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as resp:
            return (resp.status, resp.url, {k.lower(): v for k, v in resp.headers.items()},
                    resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "replace")
        except OSError:
            body = ""
        return e.code, url, {k.lower(): v for k, v in (e.headers or {}).items()}, body
    except (urllib.error.URLError, OSError) as e:
        raise PageError("unreachable", url, "fetch failed (%s)" % getattr(e, "reason", e)) from None


# ---------------------------------------------------------------------------
# Firefox over WebDriver BiDi
# ---------------------------------------------------------------------------

class BidiError(Exception):
    pass


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Firefox:
    """One Firefox for the whole run (own profile, a free local port), started on the first browser load."""

    def __init__(self, profile=PROFILE_DIR, firefox=FIREFOX, headed=False, log=None):
        self.profile, self.firefox, self.headed = Path(profile), Path(firefox), headed
        self.log = log or (lambda msg: print(msg, file=sys.stderr))
        self.proc = self.ws = self.ctx = None
        self.events, self._id = [], 0

    @property
    def mode(self):
        return "headed" if self.headed else "headless"

    def start(self):
        if self.ws is not None:
            return
        if not self.firefox.exists():
            raise PageError("browser", str(self.firefox), "no Firefox at %s" % self.firefox)
        try:
            from websockets.sync.client import connect  # lazy: the offline tests never start a browser
        except ImportError:
            raise PageError("browser", "websockets", "websockets is not installed: run the tool itself (uv reads "
                            "its script header), not `python3 <tool>`") from None
        self.profile.mkdir(parents=True, exist_ok=True)
        port = free_port()
        args = [str(self.firefox), "--no-remote", "--profile", str(self.profile),
                "--remote-debugging-port=%d" % port] + ([] if self.headed else ["--headless"])
        self._err = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self._err,
                                     start_new_session=True)
        atexit.register(self.close)
        end = time.monotonic() + 30
        while True:
            if self.proc.poll() is not None:
                self._err.seek(0)
                tail = self._err.read().decode("utf-8", "replace").strip().splitlines()
                msg = tail[-1] if tail else "exit %d" % self.proc.returncode
                if re.search(r"(?i)already running|profile.*(in use|locked)", "\n".join(tail)):
                    msg = "the profile %s is in use by another Firefox (one run at a time)" % self.profile
                self.proc = None
                raise PageError("browser", str(self.firefox), "Firefox did not start: %s" % msg)
            try:
                self.ws = connect("ws://127.0.0.1:%d/session" % port, max_size=None, open_timeout=5)
                break
            except OSError:
                if time.monotonic() > end:
                    self.close()
                    raise PageError("browser", str(self.firefox), "Firefox's WebDriver BiDi port %d did not open "
                                    "within 30 s" % port) from None
                time.sleep(0.5)
        try:
            self.cmd("session.new", {"capabilities": {}})
            self.cmd("session.subscribe", {"events": ["network.responseCompleted"]})
            self.ctx = self.cmd("browsingContext.getTree", {})["contexts"][0]["context"]
        except (BidiError, TimeoutError) as e:
            self.close()
            raise PageError("browser", str(self.firefox), "WebDriver BiDi session failed: %s" % e) from None

    def cmd(self, method, params, timeout=30):
        """Send one BiDi command and return its result; events that arrive meanwhile are kept in self.events."""
        self._id += 1
        my = self._id
        self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError("%s: no answer within %d s" % (method, timeout))
            msg = json.loads(self.ws.recv(timeout=left))
            if msg.get("id") == my:
                if "error" in msg:
                    raise BidiError("%s: %s" % (msg["error"], ((msg.get("message") or "").splitlines() or [""])[0]))
                return msg.get("result") or {}
            if msg.get("type") == "event" and msg.get("method") == "network.responseCompleted":
                self.events.append(msg["params"])
                del self.events[:-200]

    def evaluate(self, expression, timeout=30):
        """The string a JS expression gives (a promise is awaited)."""
        r = self.cmd("script.evaluate", {"expression": expression, "target": {"context": self.ctx},
                                         "awaitPromise": True, "resultOwnership": "none"}, timeout)
        if r.get("type") == "exception":
            raise BidiError("script: %s" % (r.get("exceptionDetails") or {}).get("text", "exception"))
        return (r.get("result") or {}).get("value")

    def snapshot(self):
        """(title, html, url) of the current document."""
        got = json.loads(self.evaluate(
            "JSON.stringify({t: document.title, u: location.href, h: (document.doctype ? '<!DOCTYPE ' + "
            "document.doctype.name + '>' : '') + document.documentElement.outerHTML})"))
        return got["t"], got["h"], got["u"]

    def _response(self, navigation):
        """(status, {header: value}) of the navigation's document, from network.responseCompleted."""
        mine = [e for e in self.events if e.get("context") == self.ctx and e.get("navigation") == navigation]
        if not mine:
            try:
                return int(self.evaluate("String(performance.getEntriesByType('navigation')[0]?.responseStatus "
                                         "|| 0)") or 0), {}
            except (BidiError, TimeoutError, ValueError):
                return 0, {}
        resp = mine[-1].get("response") or {}
        headers = {}
        for h in resp.get("headers") or []:
            v = h.get("value")
            headers[str(h.get("name", "")).lower()] = v.get("value", "") if isinstance(v, dict) else str(v)
        return int(resp.get("status") or 0), headers

    def _settle(self, seconds):
        end, last, same = time.monotonic() + seconds, -1, 0
        while time.monotonic() < end and same < 2:
            time.sleep(0.5)
            try:
                n = int(self.evaluate("String(document.body ? document.body.innerText.length : 0)") or 0)
            except (BidiError, TimeoutError, ValueError):
                n = -2
            same = same + 1 if n == last else 0
            last = n

    def _challenge_cleared(self, url, why, seconds, by_hand=False):
        """Wait for the challenge page to give way to a titled page: its own script (AWS WAF's runs by itself) or,
        headed, the user."""
        if by_hand:
            self.log("pageload: %s answered with a bot challenge (%s); pass it in the Firefox window (waiting up "
                     "to %d s)" % (url, why, seconds))
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(1.0)
            try:
                title, html, _ = self.snapshot()
            except (BidiError, TimeoutError, ValueError):
                continue  # the page navigates while the challenge resolves
            if title.strip() and challenge_marker(200, title, html) is None:
                return True
        return False

    def _latest_document(self):
        """(status, headers) of the newest document response in the context (after a challenge reloads it)."""
        docs = [e for e in self.events if e.get("context") == self.ctx and e.get("navigation")]
        if not docs:
            return 200, {}
        return self._response(docs[-1]["navigation"])

    def load(self, url, tabs=False):
        self.start()
        del self.events[:]
        try:
            nav = self.cmd("browsingContext.navigate", {"context": self.ctx, "url": url, "wait": "complete"},
                           NAV_TIMEOUT)
            status, headers = self._response(nav.get("navigation"))
            title, html, final = self.snapshot()
        except (BidiError, TimeoutError) as e:
            raise PageError("unreachable", url, "Firefox: %s" % e) from None
        why = challenge_marker(status, title, html, headers)
        if why:
            cleared = (self._challenge_cleared(url, why, AUTO_CHALLENGE_SECONDS) or
                       (self.headed and self._challenge_cleared(url, why, CHALLENGE_SECONDS, by_hand=True)))
            if not cleared:
                raise PageError("challenge", url, "a bot challenge to %s Firefox (%s)" % (self.mode, why))
            self._settle(RENDER_SECONDS)
            status, headers = self._latest_document()
            title, html, final = self.snapshot()
        if status in (404, 410):
            return Page(final, status, title, "", via="firefox")
        bad = refusal(status, title, html, headers)
        if bad:
            raise PageError("refused", url, "refused %s Firefox (%s)" % (self.mode, bad))
        if not tabs:
            return Page(final, status, title, html, via="firefox")
        self._settle(RENDER_SECONDS)
        try:
            sections = json.loads(self.evaluate("(%s)().then(s => JSON.stringify(s))" % TABS_JS.strip(), 60) or
                                  "null") or []
            title, html, final = self.snapshot()
        except (BidiError, TimeoutError) as e:
            raise PageError("browser", url, "reading the tab panes failed: %s" % e) from None
        return Page(final, status, title, html, [(n, h) for n, h in sections], via="firefox")

    def close(self):
        try:
            if self.ws is not None:
                try:
                    self.cmd("browser.close", {}, 10)
                except Exception:  # noqa: BLE001 - the browser may already be gone
                    pass
                self.ws.close()
        except Exception:  # noqa: BLE001 - closing at exit never masks the run's own result
            pass
        self.ws = None
        if self.proc is not None:
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                except OSError:
                    pass
            self.proc = None


# ---------------------------------------------------------------------------
# The loader: plain fetch first, Firefox when the fetch cannot read the page
# ---------------------------------------------------------------------------

_last_load = [0.0]


class Loader:
    """load(url, tabs) for the run. fetch and browser are replaceable for a test: fetch(url) -> (status, final url,
    headers, text); browser() -> an object with load(url, tabs) -> Page."""

    def __init__(self, headed=False, browser_only=False, pace=PACE_SECONDS, fetch=None, browser=None, log=None):
        self.headed, self.browser_only = headed, browser_only
        self.pace = max(pace, PACE_SECONDS) if pace else 0
        self.fetch = fetch or plain_fetch
        self.log = log or (lambda msg: print(msg, file=sys.stderr))
        self._make_browser = browser or (lambda: Firefox(headed=headed, log=self.log))
        self._browser = None

    def _wait(self):
        wait = _last_load[0] + self.pace - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_load[0] = time.monotonic()

    def browser(self):
        if self._browser is None:
            self._browser = self._make_browser()
        return self._browser

    def load(self, url, tabs=False):
        """The page at url: the plain fetch when it reads the page, else Firefox. A 404/410 is a Page with html "";
        a page neither reads raises PageError."""
        if not self.browser_only:
            self._wait()
            status, final, headers, body = self.fetch(url)
            title = html_title(body)
            if status in (404, 410):
                return Page(final, status, title, "")
            why = challenge_marker(status, title, body, headers)
            why = ("a bot challenge (%s)" % why) if why else refusal(status, title, body, headers)
            if not why and tabs and TABS_NEED_BROWSER.search(body):
                why = "tab panes a browser renders"
            if not why:
                return Page(final, status, title, body)
            self.log("pageload: %s: plain fetch got %s; loading it in %s Firefox"
                     % (url, why, "headed" if self.headed else "headless"))
        self._wait()
        return self.browser().load(url, tabs)

    def close(self):
        if self._browser is not None and hasattr(self._browser, "close"):
            self._browser.close()


_shared = {}
FORCE_BROWSER = [False]  # a tool's --browser (a debug flag): skip the plain fetch


def shared(headed=False, browser_only=None):
    """The run's one Loader; the first caller's settings win for the run."""
    if "loader" not in _shared:
        _shared["loader"] = Loader(headed=headed,
                                   browser_only=FORCE_BROWSER[0] if browser_only is None else browser_only)
    return _shared["loader"]


def force_browser(ctx=None, param=None, value=False):
    """A click callback for --browser."""
    if value:
        FORCE_BROWSER[0] = True
    return value

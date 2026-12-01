"""
Looks on GitHub for a newer release of the app, downloads its installer and checks it.

No GUI imports, so it can be tested on its own (see test_updater.py).

What it trusts, and what it checks:
  * It only talks to GitHub over HTTPS: the Releases API, then the release's own
    download link in this repository. Redirects anywhere else are refused.
  * The installer must be the one named for that version, the size GitHub lists,
    and match the SHA-256 that GitHub publishes for it. Anything else is deleted
    and reported, never run.
  * If a release has no usable installer, the app still says a new version exists,
    but only offers the download page.
"""

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

from version import __version__

REPO = "mikeymontes3000/hex-stock-min-diameter"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
RELEASE_PAGE_PREFIX = f"https://github.com/{REPO}/releases/"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
INSTALLER_NAME = "HexMinDia_Setup_v{version}.exe"

TIMEOUT_SECONDS = 10
MAX_API_BYTES = 2 * 1024 * 1024
MAX_INSTALLER_BYTES = 300 * 1024 * 1024
TEMP_PREFIX = "HexStockUpdate-"
USER_AGENT = f"HexStockCalculator/{__version__}"

_VERSION = re.compile(r"^v?([0-9]{1,6})\.([0-9]{1,6})\.([0-9]{1,6})$")
_DIGEST = re.compile(r"^sha256:([0-9a-f]{64})$")


class UpdateError(Exception):
    """Something about the update could not be trusted or completed. The message is fit to show."""


@dataclass
class Update:
    version: str                      # "1.2.0"
    page_url: str                     # where to read about it or download it by hand
    installer_url: Optional[str] = None
    size: int = 0
    sha256: str = ""
    problem: str = ""                 # why the installer can't be fetched automatically, if it can't

    @property
    def can_install(self) -> bool:
        return self.installer_url is not None


def parse_version(text) -> Optional[tuple]:
    """ "1.2.3" or "v1.2.3" -> (1, 2, 3). None for anything else, pre-release suffixes included. """
    match = _VERSION.fullmatch(text) if isinstance(text, str) else None
    return tuple(int(part) for part in match.groups()) if match else None


def allowed_url(url) -> bool:
    """True only for plain HTTPS addresses on GitHub's own hosts."""
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname or "", parts.port
    except (ValueError, AttributeError, TypeError):
        return False
    if parts.scheme != "https" or parts.username or parts.password or port not in (None, 443):
        return False
    return host in ("github.com", "api.github.com") or host.endswith(".githubusercontent.com")


class _GitHubOnlyRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_url(newurl):
            raise UpdateError("The download was redirected away from GitHub, so it was stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
    return urllib.request.build_opener(_GitHubOnlyRedirects)


def pick_update(release, current_version: str = __version__) -> Optional[Update]:
    """
    Decide what, if anything, a release from the GitHub API offers over `current_version`.
    Returns None when there is nothing newer. Raises UpdateError if the reply makes no sense.
    """
    if not isinstance(release, dict):
        raise UpdateError("GitHub's reply was not in the expected form.")
    current = parse_version(current_version)
    if current is None:
        raise UpdateError("This copy of the app has no usable version number.")
    if release.get("draft") or release.get("prerelease"):
        return None
    tag = release.get("tag_name")
    latest = parse_version(tag)
    if latest is None:
        raise UpdateError("The latest release on GitHub has no usable version number.")
    if latest <= current:
        return None

    version = ".".join(str(part) for part in latest)
    page = release.get("html_url")
    if not (isinstance(page, str) and page.startswith(RELEASE_PAGE_PREFIX) and allowed_url(page)):
        page = RELEASES_PAGE
    update = Update(version=version, page_url=page)

    name = INSTALLER_NAME.format(version=version)
    assets = release.get("assets")
    asset = next((a for a in assets if isinstance(a, dict) and a.get("name") == name), None) \
        if isinstance(assets, list) else None
    if asset is None:
        update.problem = "This release has no installer attached."
        return update

    url, size = asset.get("browser_download_url"), asset.get("size")
    digest = _DIGEST.fullmatch(asset.get("digest")) if isinstance(asset.get("digest"), str) else None
    if url != f"{DOWNLOAD_PREFIX}{tag}/{name}":
        update.problem = "The installer's download link is not this project's release link."
    elif asset.get("state", "uploaded") != "uploaded":
        update.problem = "The installer is still being uploaded."
    elif isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= MAX_INSTALLER_BYTES:
        update.problem = "The installer's listed size is not believable."
    elif digest is None:
        update.problem = "GitHub lists no SHA-256 checksum for the installer, so it can't be verified."
    else:
        update.installer_url, update.size, update.sha256 = url, size, digest.group(1)
    return update


def fetch_latest(opener=None):
    """The latest release as GitHub's API describes it, or None if the project has no releases yet."""
    request = urllib.request.Request(API_LATEST, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": USER_AGENT,
    })
    try:
        with (opener or _opener()).open(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(MAX_API_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise UpdateError(f"GitHub answered with an error ({error.code}).") from error
    except (OSError, ValueError) as error:   # URLError, timeouts and TLS failures are OSErrors
        raise UpdateError("GitHub could not be reached.") from error
    if len(body) > MAX_API_BYTES:
        raise UpdateError("GitHub's reply was larger than expected.")
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError as error:
        raise UpdateError("GitHub's reply could not be read.") from error


def check(current_version: str = __version__, opener=None) -> Optional[Update]:
    """The newer release, if there is one. Raises UpdateError if the check itself fails."""
    release = fetch_latest(opener)
    return None if release is None else pick_update(release, current_version)


def download(update: Update, directory: Optional[str] = None,
             progress: Optional[Callable[[int, int], None]] = None, opener=None) -> str:
    """
    Download the update's installer and return its path, but only if it is exactly the
    size and SHA-256 that GitHub lists. A file that fails either check is deleted.
    """
    if not update.can_install or not (update.installer_url.startswith(DOWNLOAD_PREFIX)
                                      and allowed_url(update.installer_url)):
        raise UpdateError(update.problem or "This update has no installer to download.")
    made_directory = directory is None
    if made_directory:
        directory = tempfile.mkdtemp(prefix=TEMP_PREFIX)
    path = os.path.join(directory, INSTALLER_NAME.format(version=update.version))
    request = urllib.request.Request(update.installer_url, headers={
        "Accept": "application/octet-stream",
        "User-Agent": USER_AGENT,
    })
    sha, received = hashlib.sha256(), 0
    try:
        with (opener or _opener()).open(request, timeout=TIMEOUT_SECONDS) as response, open(path, "wb") as out:
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > update.size:
                    raise UpdateError("The download is larger than GitHub says the installer is.")
                sha.update(chunk)
                out.write(chunk)
                if progress:
                    progress(received, update.size)
        if received != update.size:
            raise UpdateError("The download stopped before the installer was complete.")
        if sha.hexdigest() != update.sha256:
            raise UpdateError("The installer does not match GitHub's checksum, so it was thrown away.")
    except BaseException as error:
        _discard(path, directory if made_directory else None)
        if isinstance(error, UpdateError) or not isinstance(error, (OSError, ValueError)):
            raise
        raise UpdateError("The download failed. Check the internet connection and try again.") from error
    return path


def _discard(path, directory=None):
    try:
        os.remove(path)
    except OSError:
        pass
    if directory:
        shutil.rmtree(directory, ignore_errors=True)


def launch_installer(path: str) -> None:
    """Start the installer the way double-clicking it would, so Windows can ask for permission."""
    if sys.platform != "win32":
        raise UpdateError("The installer only runs on Windows.")
    try:
        os.startfile(path)
    except OSError as error:
        raise UpdateError("Windows could not start the installer.") from error


def remove_old_downloads(max_age_seconds: float = 24 * 3600) -> None:
    """Clear out installers this app downloaded more than a day ago. Never raises."""
    try:
        root = tempfile.gettempdir()
        for name in os.listdir(root):
            path = os.path.join(root, name)
            if (name.startswith(TEMP_PREFIX) and os.path.isdir(path) and not os.path.islink(path)
                    and time.time() - os.path.getmtime(path) > max_age_seconds):
                shutil.rmtree(path, ignore_errors=True)
    except OSError:
        pass

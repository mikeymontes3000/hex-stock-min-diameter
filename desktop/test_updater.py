"""
Checks updater.py without touching the network: GitHub's replies and the downloads are faked.

Run from the repo root:  python -m unittest discover -s desktop
"""

import hashlib
import io
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

import updater
from version import __version__

INSTALLER = b"MZ" + bytes(range(256)) * 40          # stands in for the installer's bytes
SHA256 = hashlib.sha256(INSTALLER).hexdigest()


def release(version="1.2.0", tag=None, **asset_changes):
    """What GitHub's API returns for a release of this project, with optional changes to the asset."""
    tag = f"v{version}" if tag is None else tag
    name = f"HexMinDia_Setup_v{version}.exe"
    asset = {
        "name": name,
        "state": "uploaded",
        "size": len(INSTALLER),
        "digest": f"sha256:{SHA256}",
        "browser_download_url": f"https://github.com/{updater.REPO}/releases/download/{tag}/{name}",
    }
    asset.update(asset_changes)
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "html_url": f"https://github.com/{updater.REPO}/releases/tag/{tag}",
        "assets": [{"name": "Source code.zip"}, asset],
    }


class FakeOpener:
    """Stands in for urllib's opener: hands back a canned body, or raises a canned error."""

    def __init__(self, body=b"", error=None):
        self.body, self.error, self.requests = body, error, []

    def open(self, request, timeout=None):
        self.requests.append((request, timeout))
        if self.error:
            raise self.error
        return io.BytesIO(self.body)


class Versions(unittest.TestCase):
    def test_reads_plain_and_v_prefixed_versions(self):
        self.assertEqual(updater.parse_version("1.2.3"), (1, 2, 3))
        self.assertEqual(updater.parse_version("v10.0.12"), (10, 0, 12))

    def test_rejects_everything_else(self):
        for bad in ["", "1.2", "1.2.3.4", "1.2.3-beta", "v1.2.x", " 1.2.3", "1.2.3\n", "V1.2.3",
                    "1.2.3 ", "latest", None, 123, 1.2, ["1.2.3"], "1" * 7 + ".0.0"]:
            self.assertIsNone(updater.parse_version(bad), f"{bad!r} should not parse")

    def test_compares_numbers_not_text(self):
        self.assertGreater(updater.parse_version("1.10.0"), updater.parse_version("1.9.0"))
        self.assertGreater(updater.parse_version("2.0.0"), updater.parse_version("1.99.99"))

    def test_installer_script_has_the_same_version_and_file_name(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "HexMinDia.iss"), encoding="utf-8") as script:
            text = script.read()
        self.assertEqual(re.findall(r'^#define MyAppVersion "([^"]+)"', text, re.M), [__version__])
        self.assertIn("OutputBaseFilename=HexMinDia_Setup_v{#MyAppVersion}", text)
        self.assertEqual(updater.INSTALLER_NAME.format(version=__version__), f"HexMinDia_Setup_v{__version__}.exe")
        self.assertIsNotNone(updater.parse_version(__version__))


class PickUpdate(unittest.TestCase):
    def test_newer_release_with_a_good_installer(self):
        found = updater.pick_update(release("1.2.0"), "1.1.0")
        self.assertEqual(found.version, "1.2.0")
        self.assertTrue(found.can_install)
        self.assertEqual(found.installer_url,
                         f"https://github.com/{updater.REPO}/releases/download/v1.2.0/HexMinDia_Setup_v1.2.0.exe")
        self.assertEqual((found.size, found.sha256), (len(INSTALLER), SHA256))
        self.assertEqual(found.page_url, f"https://github.com/{updater.REPO}/releases/tag/v1.2.0")

    def test_same_or_older_release_is_not_an_update(self):
        self.assertIsNone(updater.pick_update(release("1.1.0"), "1.1.0"))
        self.assertIsNone(updater.pick_update(release("1.0.9"), "1.1.0"))
        self.assertIsNone(updater.pick_update(release("1.9.0"), "1.10.0"))
        self.assertEqual(updater.pick_update(release("1.10.0"), "1.9.0").version, "1.10.0")

    def test_drafts_and_prereleases_are_ignored(self):
        for flag in ("draft", "prerelease"):
            data = release("9.0.0")
            data[flag] = True
            self.assertIsNone(updater.pick_update(data, "1.1.0"))

    def test_nonsense_replies_are_errors(self):
        for bad in [None, [], "text", {"tag_name": "nightly"}, {}]:
            with self.assertRaises(updater.UpdateError):
                updater.pick_update(bad, "1.1.0")
        with self.assertRaises(updater.UpdateError):
            updater.pick_update(release("1.2.0"), "not-a-version")

    def test_release_without_the_installer_only_offers_the_page(self):
        data = release("1.2.0")
        data["assets"] = [{"name": "Source code.zip"}, {"name": "HexMinDia_Setup_v1.1.0.exe"}]
        found = updater.pick_update(data, "1.1.0")
        self.assertEqual(found.version, "1.2.0")
        self.assertFalse(found.can_install)
        self.assertTrue(found.problem)
        for assets in (None, "x", []):
            data["assets"] = assets
            self.assertFalse(updater.pick_update(data, "1.1.0").can_install)

    def test_installer_is_refused_unless_every_detail_checks_out(self):
        name = "HexMinDia_Setup_v1.2.0.exe"
        changes = [
            {"browser_download_url": f"https://github.com/someone-else/hex-stock-min-diameter/releases/download/v1.2.0/{name}"},
            {"browser_download_url": f"http://github.com/{updater.REPO}/releases/download/v1.2.0/{name}"},
            {"browser_download_url": f"https://github.com.evil.example/{updater.REPO}/releases/download/v1.2.0/{name}"},
            {"browser_download_url": f"https://github.com/{updater.REPO}/releases/download/v1.2.0/../../x/{name}"},
            {"browser_download_url": f"https://github.com/{updater.REPO}/releases/download/v1.1.0/{name}"},
            {"browser_download_url": None},
            {"digest": None},
            {"digest": ""},
            {"digest": "sha1:" + "a" * 40},
            {"digest": "sha256:" + "a" * 63},
            {"digest": "sha256:" + "A" * 64},
            {"digest": "sha256:" + "a" * 64 + "\n"},
            {"digest": SHA256},
            {"size": 0},
            {"size": -5},
            {"size": True},
            {"size": "9000"},
            {"size": updater.MAX_INSTALLER_BYTES + 1},
            {"state": "starter"},
        ]
        for change in changes:
            found = updater.pick_update(release("1.2.0", **change), "1.1.0")
            self.assertEqual(found.version, "1.2.0")
            self.assertFalse(found.can_install, f"{change} should not be installable")
            self.assertIsNone(found.installer_url)
            self.assertTrue(found.problem)

    def test_page_link_from_elsewhere_is_replaced(self):
        for page in ["https://evil.example/releases", f"http://github.com/{updater.REPO}/releases/tag/v1.2.0",
                     "javascript:alert(1)", None, 5]:
            data = release("1.2.0")
            data["html_url"] = page
            self.assertEqual(updater.pick_update(data, "1.1.0").page_url, updater.RELEASES_PAGE)


class AllowedAddresses(unittest.TestCase):
    def test_only_https_on_github_hosts(self):
        good = ["https://github.com/a/b", "https://api.github.com/repos/a/b/releases/latest",
                "https://objects.githubusercontent.com/x", "https://release-assets.githubusercontent.com/x?sig=1",
                "https://github.com:443/a"]
        bad = ["http://github.com/a/b", "https://github.com.evil.example/a", "https://evilgithub.com/a",
               "https://githubusercontent.com.evil.example/x", "https://xgithubusercontent.com/x",
               "https://github.com@evil.example/a", "https://user:pw@github.com/a", "https://github.com:8443/a",
               "ftp://github.com/a", "file:///C:/Windows/system32/cmd.exe", "github.com/a", "", None, 7,
               "https://github.com:notaport/a"]
        for url in good:
            self.assertTrue(updater.allowed_url(url), url)
        for url in bad:
            self.assertFalse(updater.allowed_url(url), repr(url))

    def test_redirects_away_from_github_are_refused(self):
        handler = updater._GitHubOnlyRedirects()
        request = urllib.request.Request(f"https://github.com/{updater.REPO}/releases/download/v1.2.0/x.exe")
        for target in ["http://objects.githubusercontent.com/x", "https://evil.example/x.exe"]:
            with self.assertRaises(updater.UpdateError):
                handler.redirect_request(request, None, 302, "Found", {}, target)
        followed = handler.redirect_request(request, None, 302, "Found", {},
                                            "https://release-assets.githubusercontent.com/x?sig=1")
        self.assertEqual(followed.full_url, "https://release-assets.githubusercontent.com/x?sig=1")


class Check(unittest.TestCase):
    def test_asks_github_for_this_projects_latest_release(self):
        import json
        opener = FakeOpener(json.dumps(release("1.2.0")).encode())
        found = updater.check("1.1.0", opener=opener)
        self.assertEqual(found.version, "1.2.0")
        request, timeout = opener.requests[0]
        self.assertEqual(request.full_url, f"https://api.github.com/repos/{updater.REPO}/releases/latest")
        self.assertEqual(timeout, updater.TIMEOUT_SECONDS)
        self.assertTrue(request.get_header("User-agent").startswith("HexStockCalculator/"))

    def test_no_releases_yet_is_not_an_error(self):
        missing = urllib.error.HTTPError(updater.API_LATEST, 404, "Not Found", {}, None)
        self.assertIsNone(updater.check("1.1.0", opener=FakeOpener(error=missing)))

    def test_failures_become_update_errors(self):
        cases = [
            FakeOpener(error=urllib.error.HTTPError(updater.API_LATEST, 403, "rate limited", {}, None)),
            FakeOpener(error=urllib.error.HTTPError(updater.API_LATEST, 500, "boom", {}, None)),
            FakeOpener(error=urllib.error.URLError("no route to host")),
            FakeOpener(error=TimeoutError("timed out")),
            FakeOpener(b"<html>captive portal</html>"),
            FakeOpener(b"\xff\xfe not utf-8"),
            FakeOpener(b" " * (updater.MAX_API_BYTES + 1)),
            FakeOpener(b"[1, 2, 3]"),
        ]
        for opener in cases:
            with self.assertRaises(updater.UpdateError):
                updater.check("1.1.0", opener=opener)


class Download(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.update = updater.pick_update(release("1.2.0"), "1.1.0")

    def test_good_download_is_kept(self):
        seen = []
        path = updater.download(self.update, directory=self.root, progress=lambda got, total: seen.append((got, total)),
                                opener=FakeOpener(INSTALLER))
        self.assertEqual(path, os.path.join(self.root, "HexMinDia_Setup_v1.2.0.exe"))
        with open(path, "rb") as saved:
            self.assertEqual(saved.read(), INSTALLER)
        self.assertEqual(seen[-1], (len(INSTALLER), len(INSTALLER)))

    def test_asks_for_the_release_link_it_was_given(self):
        opener = FakeOpener(INSTALLER)
        updater.download(self.update, directory=self.root, opener=opener)
        self.assertEqual(opener.requests[0][0].full_url, self.update.installer_url)

    def test_wrong_bytes_are_deleted_not_kept(self):
        tampered = INSTALLER[:-1] + b"!"
        with self.assertRaises(updater.UpdateError) as raised:
            updater.download(self.update, directory=self.root, opener=FakeOpener(tampered))
        self.assertIn("checksum", str(raised.exception))
        self.assertEqual(os.listdir(self.root), [])

    def test_too_long_or_too_short_is_deleted(self):
        cases = [(INSTALLER + b"extra", "larger than GitHub says"),
                 (INSTALLER[:100], "stopped before"),
                 (b"", "stopped before")]
        for body, reason in cases:
            with self.assertRaises(updater.UpdateError) as raised:
                updater.download(self.update, directory=self.root, opener=FakeOpener(body))
            self.assertIn(reason, str(raised.exception))
            self.assertEqual(os.listdir(self.root), [])

    def test_stops_reading_once_past_the_listed_size(self):
        # A server that never stops sending must not fill the disk.
        endless = FakeOpener(INSTALLER * 200)
        served = []
        real_open = endless.open

        def counting_open(request, timeout=None):
            response = real_open(request, timeout)
            real_read = response.read
            response.read = lambda n=-1: served.append(len(chunk := real_read(n))) or chunk
            return response

        endless.open = counting_open
        with self.assertRaises(updater.UpdateError):
            updater.download(self.update, directory=self.root, opener=endless)
        self.assertLessEqual(sum(served), len(INSTALLER) + 2 * 64 * 1024)
        self.assertEqual(os.listdir(self.root), [])

    def test_network_failure_is_reported_and_leaves_nothing(self):
        for error in (urllib.error.URLError("reset"), TimeoutError("timed out"), ConnectionResetError()):
            with self.assertRaises(updater.UpdateError):
                updater.download(self.update, directory=self.root, opener=FakeOpener(error=error))
            self.assertEqual(os.listdir(self.root), [])

    def test_update_without_an_installer_is_never_fetched(self):
        opener = FakeOpener(INSTALLER)
        no_installer = updater.pick_update(release("1.2.0", digest=None), "1.1.0")
        with self.assertRaises(updater.UpdateError):
            updater.download(no_installer, directory=self.root, opener=opener)
        hand_made = updater.Update(version="1.2.0", page_url=updater.RELEASES_PAGE,
                                   installer_url="https://evil.example/setup.exe", size=len(INSTALLER), sha256=SHA256)
        with self.assertRaises(updater.UpdateError):
            updater.download(hand_made, directory=self.root, opener=opener)
        hand_made.installer_url = "https://github.com/someone-else/app/releases/download/v1.2.0/setup.exe"
        with self.assertRaises(updater.UpdateError):
            updater.download(hand_made, directory=self.root, opener=opener)
        self.assertEqual(opener.requests, [])

    def test_its_own_temp_folder_is_removed_after_a_bad_download(self):
        with mock.patch.object(tempfile, "tempdir", self.root):
            with self.assertRaises(updater.UpdateError):
                updater.download(self.update, opener=FakeOpener(b"not the installer"))
            self.assertEqual(os.listdir(self.root), [])
            path = updater.download(self.update, opener=FakeOpener(INSTALLER))
            self.assertTrue(os.path.basename(os.path.dirname(path)).startswith(updater.TEMP_PREFIX))


class Installer(unittest.TestCase):
    def test_only_starts_on_windows(self):
        with mock.patch.object(sys, "platform", "linux"):
            with self.assertRaises(updater.UpdateError):
                updater.launch_installer("/tmp/setup.exe")

    def test_starts_the_file_it_was_given(self):
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(os, "startfile", create=True) as startfile:
            updater.launch_installer(r"C:\Temp\HexMinDia_Setup_v1.2.0.exe")
            startfile.assert_called_once_with(r"C:\Temp\HexMinDia_Setup_v1.2.0.exe")
            startfile.side_effect = OSError("cancelled at the permission prompt")
            with self.assertRaises(updater.UpdateError):
                updater.launch_installer(r"C:\Temp\HexMinDia_Setup_v1.2.0.exe")


class OldDownloads(unittest.TestCase):
    def test_only_its_own_old_folders_are_removed(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        old, fresh, other = (os.path.join(root, name) for name in
                             (updater.TEMP_PREFIX + "old", updater.TEMP_PREFIX + "fresh", "SomethingElse"))
        for folder in (old, fresh, other):
            os.mkdir(folder)
            with open(os.path.join(folder, "file"), "w") as handle:
                handle.write("x")
        two_days_ago = time.time() - 2 * 24 * 3600
        os.utime(old, (two_days_ago, two_days_ago))
        os.utime(other, (two_days_ago, two_days_ago))
        with mock.patch.object(tempfile, "tempdir", root):
            updater.remove_old_downloads()
        self.assertEqual(sorted(os.listdir(root)), sorted(["SomethingElse", updater.TEMP_PREFIX + "fresh"]))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/python3
"""Offline failure-safety tests for the fixed-package OPI integration, no network."""
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__) + '/..'))
from opi.plugins import socialmediascraper as sms


class Response(io.BytesIO):
    def __init__(self, data, length=None):
        super().__init__(data)
        self.headers = {} if length is None else {'Content-Length': str(length)}


class FixedPackageSafety(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'source.deb'
        self.patches = [patch.object(sms, 'ARTIFACT_BYTES', 3),
                        patch.object(sms, 'ARTIFACT_SHA256', hashlib.sha256(b'abc').hexdigest())]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.temp.cleanup()

    def reject_response(self, data, length=None):
        with patch.object(sms.urllib.request, 'urlopen', return_value=Response(data, length)):
            with self.assertRaises(RuntimeError):
                sms._download_verified(self.path)
        self.assertFalse(self.path.exists(), 'Failure must remove only its own incomplete download')

    def test_fixed_bytes_and_digest(self):
        with patch.object(sms.urllib.request, 'urlopen', return_value=Response(b'abc', 3)) as request:
            sms._download_verified(self.path)
        self.assertEqual(self.path.read_bytes(), b'abc')
        request.assert_called_once_with(sms.ARTIFACT_URL, timeout=20)

    def test_declared_size_rejected_before_file_creation(self):
        self.reject_response(b'abc', 4)

    def test_oversized_stream_rejected_even_without_content_length(self):
        self.reject_response(b'abcd')

    def test_truncated_stream_rejected(self):
        self.reject_response(b'ab')

    def test_tampered_same_length_payload_rejected(self):
        self.reject_response(b'xyz', 3)

    def test_network_failure_does_not_create_file_or_leak_redirect(self):
        with patch.object(sms.urllib.request, 'urlopen', side_effect=URLError('synthetic temporary redirect')):
            with self.assertRaisesRegex(RuntimeError, '^Could not verify the fixed public SocialMediaScraper artifact.$'):
                sms._download_verified(self.path)
        self.assertFalse(self.path.exists())

    def test_monotonic_deadline_cleans_up(self):
        with patch.object(sms.urllib.request, 'urlopen', return_value=Response(b'abc', 3)), \
             patch.object(sms.time, 'monotonic', side_effect=[0, 121]):
            with self.assertRaises(RuntimeError):
                sms._download_verified(self.path)
        self.assertFalse(self.path.exists())

    def test_existing_unknown_destination_unchanged(self):
        self.path.write_bytes(b'private existing file')
        with patch.object(sms.urllib.request, 'urlopen', return_value=Response(b'abc', 3)):
            with self.assertRaises(RuntimeError):
                sms._download_verified(self.path)
        self.assertEqual(self.path.read_bytes(), b'private existing file')

    def test_unsupported_arch_stops_before_download_or_rpm(self):
        with patch.object(sms.opi, 'get_cpu_arch', return_value='aarch64'), \
             patch.object(sms, '_download_verified') as download, patch.object(sms, '_SocialMediaScraperRPM') as rpm:
            with self.assertRaises(RuntimeError):
                sms.SocialMediaScraper.run(sms.PACKAGE)
            download.assert_not_called()
            rpm.assert_not_called()

    def test_old_glibc_stops_before_download(self):
        with patch.object(sms.opi, 'get_cpu_arch', return_value='x86_64'), \
             patch.object(sms.platform, 'libc_ver', return_value=('glibc', '2.31')), \
             patch.object(sms, '_download_verified') as download:
            with self.assertRaises(RuntimeError):
                sms.SocialMediaScraper.run(sms.PACKAGE)
            download.assert_not_called()

    def test_unowned_install_path_is_preserved(self):
        self.path.write_bytes(b'existing user content')
        with patch.object(sms.opi, 'get_cpu_arch', return_value='x86_64'), \
             patch.object(sms.platform, 'libc_ver', return_value=('glibc', '2.38')), \
             patch.object(sms, 'INSTALL_PATHS', (str(self.path),)), \
             patch.object(sms.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, '', '')):
            with self.assertRaises(RuntimeError):
                sms._check_host()
        self.assertEqual(self.path.read_bytes(), b'existing user content')

    def test_decline_stops_before_download_or_install(self):
        with patch.object(sms, '_check_host'), patch.object(sms.opi, 'ask_yes_or_no', return_value=False), \
             patch.object(sms, '_download_verified') as download, patch.object(sms, '_SocialMediaScraperRPM') as rpm, \
             patch.object(sms.opi, 'install_packages') as install:
            sms.SocialMediaScraper.run(sms.PACKAGE)
            download.assert_not_called()
            rpm.assert_not_called()
            install.assert_not_called()


if __name__ == '__main__':
    unittest.main()

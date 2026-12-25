#!/usr/bin/python3

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import opi


class ParseRepoFilesTests(unittest.TestCase):
	def parse(self, options):
		""" Return the enabled repos of a repo file with the given options """
		with tempfile.TemporaryDirectory() as repo_dir:
			Path(repo_dir, 'demo.repo').write_text(f'[demo]\nname=Demo\n{options}\n')
			with patch.object(opi, 'REPO_DIR', repo_dir):
				return list(opi.get_repos())

	def test_percent_sign(self):
		repos = self.parse('enabled=1\nbaseurl=https://example.com/my%20repo/')
		self.assertEqual([repo.url for repo in repos], ['https://example.com/my%20repo/'])

	def test_enabled_by_default(self):
		self.assertEqual([repo.alias for repo in self.parse('baseurl=https://example.com/')], ['demo'])

	def test_boolean_values(self):
		for value, expected in [('1', True), ('true', True), ('yes', True), ('on', True),
				('0', False), ('false', False), ('no', False), ('off', False)]:
			with self.subTest(value=value):
				self.assertEqual(bool(self.parse(f'enabled={value}\nbaseurl=https://example.com/')), expected)
				repo, = self.parse(f'enabled=1\nautorefresh={value}\nbaseurl=https://example.com/')
				self.assertEqual(repo.auto_refresh, expected)

	def test_no_autorefresh_by_default(self):
		repo, = self.parse('enabled=1\nbaseurl=https://example.com/')
		self.assertFalse(repo.auto_refresh)


if __name__ == '__main__':
	unittest.main()

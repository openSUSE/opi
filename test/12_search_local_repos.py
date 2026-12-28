#!/usr/bin/python3

from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import opi

TABLE = '''Loading repository data...
Reading installed packages...

S  | Name | Type    | Version | Arch   | Repository
---+------+---------+---------+--------+------------------
   | demo | package | 1.0-1   | noarch | repo-a
   | demo | package | 1.1-1   | noarch | repo-a
   | demo | package | 1.0-2   | noarch | repo-b
i  | demo | package | 1.0-1   | noarch | (System Packages)
'''
NO_RESULTS = '''Loading repository data...
Reading installed packages...
No matching items found.
'''
SKIPPED = '''Warning: The metadata cache needs to be built for the 'repo-c' repository. You can run 'zypper refresh' as root to do this.
Warning: Skipping repository 'repo-c' because of the above error.
'''


class SearchLocalReposTests(unittest.TestCase):
	def search(self, output, returncode=0):
		""" Run search_local_repos() with the given zypper result """
		def check_output(cmd, **kwargs):
			if returncode:
				raise subprocess.CalledProcessError(returncode, cmd, output=output.encode())
			return output.encode()

		repos = [opi.Repository(alias, alias, f'https://example.com/{alias}', True) for alias in ('repo-a', 'repo-b', 'repo-c')]
		with patch.object(opi.subprocess, 'check_output', side_effect=check_output), \
				patch.object(opi, 'get_repos', return_value=repos):
			packages = opi.search_local_repos('demo')
		return [(p.repository.alias, p.version, p.release) for p in packages]

	def test_results(self):
		self.assertEqual(self.search(TABLE), [('repo-a', '1.1', '1'), ('repo-b', '1.0', '2')])

	def test_results_are_kept_if_some_repos_are_skipped(self):
		self.assertEqual(self.search(SKIPPED + TABLE, 106), [('repo-a', '1.1', '1'), ('repo-b', '1.0', '2')])

	def test_no_results_and_some_repos_are_skipped(self):
		self.assertEqual(self.search(SKIPPED + NO_RESULTS, 106), [])

	def test_no_results(self):
		self.assertEqual(self.search(NO_RESULTS, 104), [])

	def test_other_errors_are_raised(self):
		with self.assertRaises(subprocess.CalledProcessError):
			self.search('', 4)


if __name__ == '__main__':
	unittest.main()

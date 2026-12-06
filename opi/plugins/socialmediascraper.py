# Contributed under OPI's existing GPLv3 license; AI-assisted implementation.
# This packages an existing public MIT stdio adapter; it does not implement one.
import hashlib
import os
import platform
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import opi
from opi import deb, rpmbuild
from opi.plugins import BasePlugin

PACKAGE = 'socialmediascraper-mcp'
VERSION = '0.1.1'
ARTIFACT_URL = (
    'https://github.com/shisan12323/proto-socialmediascraper-mcp/releases/'
    'download/v0.1.1/socialmediascraper-mcp_0.1.1-1_amd64.deb'
)
ARTIFACT_BYTES = 30737852
ARTIFACT_SHA256 = '969eff04e191c0db1c0f8f1e0b284725193b3be75d573b2ebf0de17bc170f12f'
INSTALL_PATHS = (
    '/usr/bin/socialmediascraper-mcp',
    '/usr/lib/socialmediascraper-mcp',
    '/usr/share/doc/socialmediascraper-mcp',
)


def _check_host():
    if opi.get_cpu_arch() != 'x86_64':
        raise RuntimeError('This fixed SocialMediaScraper development package supports x86_64 only.')
    libc, version = platform.libc_ver()
    try:
        enough = tuple(int(v) for v in version.split('.')[:2]) >= (2, 34)
    except ValueError:
        enough = False
    if libc != 'glibc' or not enough:
        raise RuntimeError('The bundled Node runtime requires glibc >=2.34; this host is unsupported.')
    for path in INSTALL_PATHS:
        if not (Path(path).exists() or Path(path).is_symlink()):
            continue
        owner = subprocess.run(['rpm', '-qf', '--qf', '%{NAME}', path],
                               capture_output=True, text=True, check=False)
        if owner.returncode != 0 or owner.stdout.strip() != PACKAGE:
            raise RuntimeError('Existing unowned/different-package path would be overwritten: ' + path)


def _download_verified(destination):
    """Fixed-size/SHA public artifact, bounded time; never replace an existing file."""
    destination = Path(destination)
    created = False
    try:
        deadline = time.monotonic() + 120
        with urllib.request.urlopen(ARTIFACT_URL, timeout=20) as response:
            size = response.headers.get('Content-Length')
            if size is not None and int(size) != ARTIFACT_BYTES:
                raise RuntimeError('Fixed public artifact Content-Length mismatch.')
            digest = hashlib.sha256()
            received = 0
            with destination.open('xb') as output:
                created = True
                while True:
                    if time.monotonic() > deadline:
                        raise RuntimeError('Fixed public artifact download exceeded its deadline.')
                    block = response.read(min(256 * 1024, ARTIFACT_BYTES + 1 - received))
                    if not block:
                        break
                    received += len(block)
                    if received > ARTIFACT_BYTES:
                        raise RuntimeError('Fixed public artifact exceeds its maximum size.')
                    digest.update(block)
                    output.write(block)
            if received != ARTIFACT_BYTES or digest.hexdigest() != ARTIFACT_SHA256:
                raise RuntimeError('Fixed public artifact size/SHA256 mismatch.')
    except (OSError, ValueError, urllib.error.URLError, RuntimeError):
        if created:
            destination.unlink(missing_ok=True)
        # Do not print temporary redirect URLs or leave partial/unknown payloads.
        raise RuntimeError('Could not verify the fixed public SocialMediaScraper artifact.') from None


class _SocialMediaScraperRPM(rpmbuild.RPMBuild):
    def mkspec(self):
        spec = super().mkspec()
        # Prebuilt official Node is copied byte-for-byte, not locally recompiled.
        spec = '%global __strip /bin/true\n' + spec
        spec = spec.replace('License:   n/a',
                            'License:   MIT AND Apache-2.0 AND BSD-3-Clause AND LicenseRef-Nodejs-Bundled-Notices')
        # Bundled application scripts run through the private Node binary; the
        # actual ELF/runtime and shell dependencies remain automatically found.
        spec = '%global __requires_exclude_from ^/usr/lib/socialmediascraper-mcp/app/.*$\n' + spec
        return spec


class SocialMediaScraper(BasePlugin):
    main_query = PACKAGE
    description = 'SocialMediaScraper stdio MCP: local request planning; paid data off by default'
    queries = [main_query, 'socialmediascraper']

    @classmethod
    def run(cls, query):
        _check_host()
        print('Website/docs: https://socialmediascraper.org/docs/')
        print('Free MIT adapter, archive0.1.1/protocol0.1.0, dated197-operation catalog.')
        print('The separate social-data service needs an account/key, prepaid access and explicit paid opt-in.')
        print('This installer makes no data request and does not enable paid execution. No key or credits included.')
        if not opi.ask_yes_or_no(
            'Install fixed development archive0.1.1-1 (30,737,852 bytes, verified SHA256), '
            'with private Node22.23.5, converted to a locally built UNSIGNED RPM?', default_answer='n'
        ):
            return
        rpm = _SocialMediaScraperRPM(PACKAGE, VERSION, cls.description, 'x86_64', files=[
            INSTALL_PATHS[0], INSTALL_PATHS[1], '%dir ' + INSTALL_PATHS[2],
            '%doc ' + INSTALL_PATHS[2] + '/README.md',
            '%license ' + INSTALL_PATHS[2] + '/Node-LICENSE',
            '%license ' + INSTALL_PATHS[2] + '/copyright',
        ])
        archive = Path(rpm.tmpdir.name) / 'source.deb'
        extracted = Path(rpm.tmpdir.name) / 'source'
        _download_verified(archive)
        deb.extract_deb(str(archive), str(extracted))
        for path in INSTALL_PATHS:
            source = extracted / path.lstrip('/')
            if not source.exists() or source.is_symlink():
                raise RuntimeError('Missing/unsafe fixed artifact payload: ' + path)
            rpmbuild.copy(str(source), os.path.join(rpm.buildroot, path.lstrip('/')))
        rpm.build()
        # The OPI path used by other local-build plugins; the user explicitly
        # selected a locally built unsigned RPM. No vendor signing is claimed.
        opi.install_packages([rpm.rpmfile_path], allow_unsigned=True, non_interactive=True)

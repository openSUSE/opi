import hashlib
import subprocess
import requests
from shutil import which
from opi import install_packages

SNAP_ARCHITECTURES = {
	'x86_64': 'amd64',
	'aarch64': 'arm64',
	'ppc64le': 'ppc64el',
	'armv7l': 'armhf',
	'i586': 'i386',
}
CHANNEL_RISKS = ['stable', 'candidate', 'beta', 'edge']

def http_get_json(url):
	r = requests.get(url, headers={'Snap-Device-Series': '16'}, timeout=30)
	r.raise_for_status()
	return r.json()

def get_snap_channels(snap, arch=None, track='latest'):
	"""
		Return all channels of a snap ordered from stable to edge.
		arch is an RPM architecture (e.g. x86_64) and gets mapped to the snap one (e.g. amd64).
	"""
	channels = http_get_json(f'https://api.snapcraft.io/v2/snaps/info/{snap}')['channel-map']
	channels = [c for c in channels if c['channel']['track'] == track]
	if arch:
		arch = SNAP_ARCHITECTURES.get(arch, arch)
		channels = [c for c in channels if c['channel']['architecture'] == arch]
	channels = [c for c in channels if c['channel']['name'] in CHANNEL_RISKS]
	channels.sort(key=lambda c: CHANNEL_RISKS.index(c['channel']['name']))
	return [{
		"channel": c['channel']['name'],
		"version": c['version'],
		"revision": c['revision'],
		"url": c['download']['url'],
		"size": c['download']['size'],
		"sha3_384": c['download']['sha3-384'],
	} for c in channels]

def get_snap(snap, channel='stable', arch=None):
	channels = [c for c in get_snap_channels(snap, arch) if c['channel'] == channel]
	return channels[0] if channels else None

def verify_snap(snap_path, s):
	""" Check a downloaded snap against the size and sha3-384 digest announced by the snap store """
	h = hashlib.sha3_384()
	size = 0
	with open(snap_path, 'rb') as f:
		for chunk in iter(lambda: f.read(1024*1024), b''):
			h.update(chunk)
			size += len(chunk)
	return size == s['size'] and h.hexdigest() == s['sha3_384']

def extract_snap(snap, target_dir):
	if not which('unsquashfs'):
		print("Installing requirement: squashfs")
		install_packages(['squashfs'], no_recommends=True, non_interactive=True)
	subprocess.check_call(['unsquashfs', '-d', target_dir, snap])

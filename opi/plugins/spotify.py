import mmap
import os
import re
import subprocess
import tempfile
from termcolor import cprint
import opi
from opi.plugins import BasePlugin
from opi import rpmbuild
from opi import snap
from opi import http

# Bump when the packaging changes, so that existing installations of the same Spotify version get replaced
RPM_RELEASE = '1'
# Libraries loaded via dlopen() at runtime are invisible to the automatic requires of rpm
DLOPEN_REQUIRES = ['libcurl']
DLOPEN_RECOMMENDS = ['libavcodec', 'libavformat', 'libpulse', 'libsecret-1']

def get_installed_version(package):
	try:
		return subprocess.check_output(['rpm', '-q', '--qf', '%{VERSION}-%{RELEASE}', package], stderr=subprocess.DEVNULL).decode()
	except subprocess.CalledProcessError:
		return None

def find_bundled_libs(path):
	libs = []
	for root, _, files in os.walk(path):
		libs.extend(os.path.join(root, f) for f in files if re.match(r'.+\.so(\.\d+)*$', f))
	return sorted(lib for lib in libs if os.path.isfile(lib))

def find_dlopen_sonames(binaries, libs):
	""" Return the sonames (e.g. libavcodec.so.61) of each lib referenced by the binaries, newest first """
	pattern = re.compile(rb'(' + b'|'.join(re.escape(lib).encode() for lib in libs) + rb')\.so\.(\d+)')
	versions = {lib: set() for lib in libs}
	for binary in binaries:
		if not os.path.getsize(binary):
			continue
		with open(binary, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
			for lib, version in pattern.findall(m):
				versions[lib.decode()].add(int(version))
	return {lib: [f'{lib}.so.{v}' for v in sorted(v_set, reverse=True)] for lib, v_set in versions.items()}

def soname_dependency(sonames):
	deps = [f'{soname}()(64bit)' for soname in sonames]
	return deps[0] if len(deps) == 1 else f"({' or '.join(deps)})"

class Spotify(BasePlugin):
	main_query = 'spotify'
	description = 'Listen to music for a monthly fee'
	queries = [main_query]

	@classmethod
	def run(cls, query):
		arch = opi.get_cpu_arch()
		channels = snap.get_snap_channels('spotify', arch=arch)
		if not channels:
			print(f"No spotify snap found for {arch}")
			return

		# skip channels that just carry the same version as a more stable one
		options = []
		for c in channels:
			if c['version'] not in [o['version'] for o in options]:
				options.append(c)
		s = options[0]
		if len(options) > 1:
			s = opi.ask_for_option(options, question='Pick a snap channel (0 to quit):',
			                       option_filter=lambda c: f"{c['channel']}: {c['version']}", disable_pager=True)

		if get_installed_version('spotify') == f"{s['version']}-{RPM_RELEASE}":
			print(f"spotify {s['version']} is already installed and up to date")
			return
		if not opi.ask_yes_or_no(f"Do you want to install spotify release {s['version']} ({s['channel']}) converted to RPM from snapcraft repo?"):
			return

		binary_path = 'usr/bin/spotify'
		data_path = 'usr/share/spotify'
		desktop_path = 'usr/share/applications/spotify.desktop'

		with tempfile.TemporaryDirectory() as tmpdir:
			snap_path = os.path.join(tmpdir, 'spotify.snap')
			snap_path_extracted = os.path.join(tmpdir, 'spotify')
			http.download_file(s['url'], snap_path)
			if not snap.verify_snap(snap_path, s):
				cprint("The downloaded snap does not match the size and checksum announced by the snap store", 'red')
				return
			snap.extract_snap(snap_path, snap_path_extracted)
			os.remove(snap_path)

			data_src = os.path.join(snap_path_extracted, data_path)
			bundled_libs = find_bundled_libs(data_src)
			binaries = [os.path.join(data_src, 'spotify')] + bundled_libs
			sonames = find_dlopen_sonames(binaries, DLOPEN_REQUIRES + DLOPEN_RECOMMENDS)
			requires = ["xdg-utils"] + [soname_dependency(sonames[lib]) for lib in DLOPEN_REQUIRES if sonames[lib]]
			recommends = [soname_dependency(sonames[lib]) for lib in DLOPEN_RECOMMENDS if sonames[lib]]

			rpm = rpmbuild.RPMBuild('spotify', s['version'], cls.description, arch,
				release = RPM_RELEASE,
				conflicts = ["spotify-client"],
				requires = requires,
				recommends = recommends,
				# bundled libs come with the package: don't require them and don't offer them to the system
				requires_exclude = [os.path.basename(lib).replace('.', r'\.') + '[(]' for lib in bundled_libs],
				provides_exclude_from = [f"/{data_path}/"],
				files = [
					f"/{binary_path}",
					f"/{data_path}"
				]
			)

			binary_abspath = os.path.join(rpm.buildroot, binary_path)
			rpmbuild.copy(os.path.join(snap_path_extracted, binary_path), binary_abspath)

			data_abspath = os.path.join(rpm.buildroot, data_path)
			rpmbuild.copy(data_src, data_abspath)

			desktop_src = os.path.join(data_src, 'spotify.desktop')
			if os.path.isfile(desktop_src):
				rpmbuild.copy(desktop_src, os.path.join(rpm.buildroot, desktop_path))
				rpm.files.append(f"/{desktop_path}")
			else:
				rpm.add_desktop_file(cmd="spotify %U", icon="/usr/share/spotify/icons/spotify-linux-128.png",
				                     Categories="Audio;Music;Player;AudioVideo;",
				                     MimeType="x-scheme-handler/spotify",
				                     StartupWMClass="spotify"
				)

			rpm.build()
			opi.install_packages([rpm.rpmfile_path], allow_unsigned=True)
			print("spotify is not updated by zypper, run 'opi spotify' again to update it.")

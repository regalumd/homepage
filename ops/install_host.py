#!/usr/bin/env python3
"""Install reviewed helper and seed a release. Does NOT change nginx or enable AWS."""
import argparse
import importlib.util
import json
import os
import pwd
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('site_rules', REPO / 'scripts/site.py')
rules = importlib.util.module_from_spec(spec)
sys.modules['site_rules'] = rules
spec.loader.exec_module(rules)
spec = importlib.util.spec_from_file_location('website_deploy', REPO / 'ops/deploy.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)

parser = argparse.ArgumentParser()
parser.add_argument('--archive', required=True)
parser.add_argument('--checksum', required=True)
parser.add_argument('--release', required=True)
args = parser.parse_args()
if os.geteuid() != 0:
    parser.error('Run as root after reviewing the files')
deploy.check_release(args.release)
if rules.digest(args.archive) != args.checksum:
    parser.error('Bootstrap archive checksum mismatch')
root = Path('/var/www/regal-website')
if root.exists():
    parser.error('Website directory already exists; refusing to overwrite an existing installation')
for existing in ['/usr/local/lib/regal-website', '/etc/systemd/system/regal-website-recover.service', '/etc/systemd/system/regal-website-recover.timer']:
    if Path(existing).exists() or Path(existing).is_symlink():
        parser.error('Refusing to overwrite existing installation path: ' + existing)
try:
    pwd.getpwnam('regal-deploy')
    parser.error('regal-deploy already exists; verify its purpose before installation')
except KeyError:
    pass
# Validate all bytes before provisioning the host.
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    deploy.extract(args.archive, Path(tmp))
    rules.validate(Path(tmp), args.release)
subprocess.run(['useradd', '--system', '--home-dir', '/nonexistent', '--no-create-home', '--shell', '/usr/sbin/nologin', 'regal-deploy'], check=True)
identity = pwd.getpwnam('regal-deploy')
for name in ['', 'releases', 'records', 'staging']:
    path = root / name
    path.mkdir(exist_ok=True)
    path.chmod(0o755 if name in ['', 'releases'] else 0o700)
    os.chown(path, identity.pw_uid, identity.pw_gid)
release = root / 'releases' / args.release
release.mkdir()
deploy.extract(args.archive, release)
rules.validate(release, args.release)
for directory in sorted((p for p in release.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
    deploy.sync_directory(directory)
deploy.sync_directory(release)
deploy.sync_directory(release.parent)
deploy.atomic_json(root / 'records' / (args.release + '.json'), {'checksum': args.checksum, 'successful': True})
deploy.atomic_json(root / 'history.json', [args.release])
(root / 'current').symlink_to('releases/' + args.release)
for p in [root, *root.rglob('*')]:
    os.chown(p, identity.pw_uid, identity.pw_gid, follow_symlinks=False)
library = Path('/usr/local/lib/regal-website')
library.mkdir(mode=0o755, exist_ok=True)
for source, name in [(REPO / 'scripts/site.py', 'site_rules.py'), (REPO / 'ops/deploy.py', 'deploy.py')]:
    target = library / name
    shutil.copyfile(source, target)
    target.chmod(0o644)
    os.chown(target, 0, 0)
for name in ['regal-website-recover.service', 'regal-website-recover.timer']:
    target = Path('/etc/systemd/system') / name
    if target.exists():
        raise RuntimeError('Refusing to overwrite existing unit: ' + name)
    shutil.copyfile(REPO / 'ops' / name, target)
    target.chmod(0o644)
subprocess.run(['systemctl', 'daemon-reload'], check=True)
subprocess.run(['systemctl', 'enable', '--now', 'regal-website-recover.timer'], check=True)
print('Helper and recovery timer installed. Nginx, research applications, and AWS settings were not changed.')

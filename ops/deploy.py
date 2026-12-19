#!/usr/bin/env python3
"""Administrator-installed helper. Never run the copy from a deployment artifact."""
import argparse
import fcntl
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, '/usr/local/lib/regal-website')
from site_rules import MAX_FILE, MAX_TOTAL, RELEASE_RE, allowed, digest, validate

ROOT = Path('/var/www/regal-website')
PUBLIC = 'https://regal.umd.edu'
RETENTION = 5
CONFIRM_SECONDS = 600


def atomic_json(path, data):
    temp = path.with_suffix('.tmp')
    with temp.open('w') as f:
        json.dump(data, f, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)
    sync_directory(path.parent)


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def check_release(release):
    if not RELEASE_RE.fullmatch(release):
        raise ValueError('Invalid release identifier')
    return release


def active(root):
    p = root / 'current'
    if not p.is_symlink():
        raise ValueError('current must be an administrator-created symlink')
    target = os.readlink(p)
    if not target.startswith('releases/') or target != 'releases/' + Path(target).name:
        raise ValueError('Invalid current target')
    return check_release(Path(target).name)


def switch(root, release):
    check_release(release)
    if not (root / 'releases' / release).is_dir():
        raise ValueError('Release not installed')
    temp = root / '.current-next'
    temp.unlink(missing_ok=True)
    temp.symlink_to('releases/' + release)
    os.replace(temp, root / 'current')
    sync_directory(root)


def extract(archive, destination):
    """Extract regular, allowlisted files only, without tarfile.extract()."""
    total = 0
    seen = set()
    with tarfile.open(archive, 'r:gz') as tar:
        for item in tar:
            if not item.isfile() or item.name in seen:
                raise ValueError('Archive contains a link, directory, special file, or duplicate')
            if item.name not in {'release.json', 'manifest.json'} and not allowed(item.name):
                raise ValueError('Archive contains a forbidden website path')
            if item.size < 0 or item.size > MAX_FILE:
                raise ValueError('Invalid archive member size')
            if item.name in {'release.json', 'manifest.json'} and item.size > 1024 * 1024:
                raise ValueError('Deployment metadata exceeds size limit')
            seen.add(item.name)
            total += item.size
            if total > MAX_TOTAL or len(seen) > 10000:
                raise ValueError('Archive exceeds deployment limits')
            path = destination / item.name
            path.parent.mkdir(parents=True, exist_ok=True)
            stream = tar.extractfile(item)
            with path.open('xb') as f:
                shutil.copyfileobj(stream, f, length=1024 * 1024)
                f.flush()
                os.fsync(f.fileno())
            path.chmod(0o644)
    return total


def fetch(release, checksum, path):
    check_release(release)
    if not re.fullmatch('[0-9a-f]{64}', checksum):
        raise ValueError('Invalid checksum')
    url = f'https://github.com/regalumd/homepage/releases/download/{release}/site.tar.gz'
    req = urllib.request.Request(url, headers={'User-Agent': 'regal-website-deploy'})
    total = 0
    with urllib.request.urlopen(req, timeout=60) as response, path.open('xb') as f:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_TOTAL + 10 * 1024 * 1024:
                raise ValueError('Download exceeds deployment limit')
            f.write(chunk)
    if digest(path) != checksum:
        raise ValueError('Archive checksum mismatch')


def read_json(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def recover(root, now=None):
    state = read_json(root / 'pending.json')
    if state and (now if now is not None else time.time()) >= state['deadline']:
        if active(root) == state['release']:
            switch(root, state['previous'])
        (root / 'pending.json').unlink()
        sync_directory(root)
        print('Recovered expired unconfirmed deployment: ' + state['release'])
        prune(root)
    for path in (root / 'staging').glob('stage-*'):
        if path.is_dir() and not path.is_symlink() and time.time() - path.stat().st_mtime > 1200:
            shutil.rmtree(path)


def install(root, release, checksum):
    check_release(release)
    if not re.fullmatch('[0-9a-f]{64}', checksum):
        raise ValueError('Invalid checksum')
    existing = root / 'releases' / release
    record = root / 'records' / (release + '.json')
    if existing.exists():
        if read_json(record, {}).get('checksum') != checksum:
            raise ValueError('Existing release has a different checksum')
        validate(existing, release)
        return
    if shutil.disk_usage(root).free < 2 * MAX_TOTAL + 1024 * 1024 * 1024:
        raise ValueError('Insufficient disk space; current website preserved')
    with tempfile.TemporaryDirectory(prefix='stage-', dir=root / 'staging') as temp:
        temp = Path(temp)
        archive = temp / 'site.tar.gz'
        fetch(release, checksum, archive)
        output = temp / 'site'
        output.mkdir()
        extract(archive, output)
        validate(output, release)
        for directory in sorted((p for p in output.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            sync_directory(directory)
        sync_directory(output)
        os.rename(output, existing)
        sync_directory(existing.parent)
    atomic_json(record, {'checksum': checksum, 'created': time.time(), 'successful': False})


def begin(root, release, checksum):
    if (root / 'pending.json').exists():
        raise ValueError('Another deployment is waiting for confirmation')
    install(root, release, checksum)
    previous = active(root)
    if previous == release:
        print('Release is already active')
        return
    # Durable intent precedes the atomic link change. A timer recovers interruptions.
    atomic_json(root / 'pending.json', {'release': release, 'previous': previous, 'deadline': time.time() + CONFIRM_SECONDS})
    switch(root, release)
    print('Activated ' + release + '; confirmation required within 10 minutes')


def confirm(root, release):
    check_release(release)
    if active(root) != release:
        raise ValueError('Refusing to confirm a release that is not active')
    state = read_json(root / 'pending.json')
    if state and state['release'] != release:
        raise ValueError('Pending release mismatch')
    history = read_json(root / 'history.json', [])
    if not history or history[-1] != release:
        history.append(release)
    atomic_json(root / 'history.json', history[-100:])
    record = root / 'records' / (release + '.json')
    data = read_json(record, {})
    data.update(successful=True, confirmed=time.time())
    atomic_json(record, data)
    if state:
        (root / 'pending.json').unlink()
        sync_directory(root)
    prune(root)
    print('Confirmed ' + release)


def rollback(root, expected):
    """Only undo this deployment, never a later operator's deployment."""
    check_release(expected)
    if active(root) != expected:
        print('Rollback skipped: active release has changed')
        return
    state = read_json(root / 'pending.json')
    if not state or state['release'] != expected:
        raise ValueError('No matching unconfirmed deployment to roll back')
    switch(root, state['previous'])
    (root / 'pending.json').unlink()
    sync_directory(root)
    print('Restored ' + state['previous'])


def previous(root):
    current = active(root)
    for release in reversed(read_json(root / 'history.json', [])):
        if release != current and (root / 'releases' / release).is_dir():
            return release
    raise ValueError('No previous successful release retained')


def prune(root):
    keep = {active(root)}
    history = read_json(root / 'history.json', [])
    for release in reversed(history):
        keep.add(release)
        if len(keep) >= RETENTION:
            break
    for path in (root / 'releases').iterdir():
        if RELEASE_RE.fullmatch(path.name) and path.name not in keep:
            shutil.rmtree(path)
            (root / 'records' / (path.name + '.json')).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['deploy', 'confirm', 'abort', 'previous', 'recover', 'status'])
    parser.add_argument('release', nargs='?', default='')
    parser.add_argument('checksum', nargs='?', default='')
    args = parser.parse_args()
    os.umask(0o022)
    with (ROOT / 'deploy.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recover(ROOT)
        if args.action == 'deploy':
            begin(ROOT, args.release, args.checksum)
        elif args.action == 'confirm':
            confirm(ROOT, args.release)
        elif args.action == 'abort':
            rollback(ROOT, args.release)
        elif args.action == 'previous':
            target = previous(ROOT)
            checksum = read_json(ROOT / 'records' / (target + '.json'))['checksum']
            begin(ROOT, target, checksum)
        elif args.action == 'status':
            print(json.dumps({'active': active(ROOT), 'pending': read_json(ROOT / 'pending.json')}))
        print('ACTIVE_RELEASE=' + active(ROOT))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('Deployment error: ' + str(error), file=sys.stderr)
        sys.exit(1)

#!/usr/bin/env python3
"""Verify the public release and small website files without downloading videos."""
import argparse
import hashlib
import json
import time
import urllib.request
from urllib.parse import quote

BASE = 'https://regal.umd.edu/'


def get(name, release, method='GET'):
    request = urllib.request.Request(BASE + quote(name, safe='/') + '?deployment=' + release,
                                     method=method, headers={'Cache-Control': 'no-cache'})
    with urllib.request.urlopen(request, timeout=20) as response:
        if response.status != 200:
            raise ValueError('Unexpected HTTP status for ' + name)
        return response.read(4 * 1024 * 1024) if method == 'GET' else b''


def verify(release):
    if json.loads(get('release.json', release)) != {'release': release}:
        raise ValueError('Public release identity does not match')
    manifest = json.loads(get('manifest.json', release))
    for name in ['index.html', 'projects.html', 'publications.html', 'team.html', 'collaborate.html', 'lab.css']:
        if hashlib.sha256(get(name, release)).hexdigest() != manifest.get(name):
            raise ValueError('Public file differs from release: ' + name)
    if hashlib.sha256(get('', release)).hexdigest() != manifest['index.html']:
        raise ValueError('Homepage route does not serve the release index')
    for name in manifest:
        if name.startswith('video/'):
            get(name, release, 'HEAD')
    if json.loads(get('release.json', release)) != {'release': release}:
        raise ValueError('Release changed during verification')
    print('HTTPS, release identity, six website files, and video availability verified.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('release')
    args = parser.parse_args()
    for attempt in range(3):
        try:
            verify(args.release)
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5)

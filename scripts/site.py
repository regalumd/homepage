#!/usr/bin/env python3
"""Build an allowlisted static site; no third-party Python dependencies."""
import argparse
import hashlib
import json
import re
import shutil
import tarfile
import urllib.request
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

REQUIRED = {'index.html', 'projects.html', 'publications.html', 'team.html', 'collaborate.html', 'lab.css'}
DIRECTORIES = {'assets', 'images', 'css', 'js', 'video', 'pages'}
EXTENSIONS = {'.html', '.css', '.js', '.json', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico', '.woff', '.woff2', '.ttf', '.pdf', '.mp4', '.mov', '.webm', '.txt', '.xml'}
RESERVED = {'api', 'eve', 'evelyn', 'demo', 'cityflow', 'conversation_lab', 'eve_wiki', 'test_persona', 'test_persona_internal', 'evelyn_backup_0222'}
MAX_FILE = 200 * 1024 * 1024
MAX_TOTAL = 600 * 1024 * 1024
RELEASE_RE = re.compile(r'site-[0-9a-f]{40}-[0-9]+-[0-9]+')
MEDIA_RE = re.compile(r'https://github\.com/regalumd/homepage/releases/download/media-[A-Za-z0-9._-]+/[A-Za-z0-9._-]+')


def allowed(name):
    p = PurePosixPath(name)
    return (bool(name) and not p.is_absolute() and str(p) == name
            and all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', part) for part in p.parts)
            and p.parts[0] not in RESERVED and p.suffix.lower() in EXTENSIONS
            and (len(p.parts) == 1 or p.parts[0] in DIRECTORIES)
            and name not in {'media.json', 'README.md', 'release.json', 'manifest.json'})


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


class References(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []
        self.title = False
    def handle_starttag(self, tag, attrs):
        self.title |= tag == 'title'
        for key, value in attrs:
            if value and key in {'src', 'href', 'poster'}:
                self.refs.append(value)
            if value and key == 'srcset':
                self.refs.extend(x.strip().split()[0] for x in value.split(','))


def validate(root, release=None):
    root = Path(root)
    files = {p.relative_to(root).as_posix(): p for p in root.rglob('*') if p.is_file()}
    if REQUIRED - files.keys():
        raise ValueError('Missing required files: ' + ', '.join(sorted(REQUIRED - files.keys())))
    total = 0
    for name, path in files.items():
        if path.is_symlink() or any(x.is_symlink() for x in path.parents if x != root.parent):
            raise ValueError('Symlinks are not allowed: ' + name)
        if name not in {'release.json', 'manifest.json'} and not allowed(name):
            raise ValueError('Not a website path: ' + name)
        size = path.stat().st_size
        total += size
        if size > MAX_FILE or total > MAX_TOTAL:
            raise ValueError('Website size limit exceeded')
        if path.suffix == '.html':
            text = path.read_text(encoding='utf-8')
            parser = References()
            parser.feed(text)
            if not parser.title or not re.search(r'<!doctype\s+html', text, re.I):
                raise ValueError('HTML needs a doctype and title: ' + name)
            refs = parser.refs
        elif path.suffix == '.css':
            refs = [x.strip(' \"\'') for x in re.findall(r'url\(([^)]+)\)', path.read_text())]
        else:
            refs = []
        for ref in refs:
            u = urlsplit(ref)
            if u.scheme or u.netloc or not u.path:
                continue
            rel = unquote(u.path)
            if rel.startswith('/') and rel.lstrip('/').split('/')[0] in RESERVED:
                continue  # Existing research links are not packaged.
            dest = (root / rel.lstrip('/') if rel.startswith('/') else path.parent / rel).resolve()
            if not dest.is_relative_to(root.resolve()):
                raise ValueError('Reference escapes website: ' + ref)
            if not dest.exists():
                raise ValueError(f'{name}: missing local file {ref}')
    if release:
        metadata = json.loads((root / 'release.json').read_text())
        if metadata != {'release': release}:
            raise ValueError('Release marker mismatch')
        manifest = json.loads((root / 'manifest.json').read_text())
        actual = {name: digest(p) for name, p in files.items() if name != 'manifest.json'}
        if actual != manifest:
            raise ValueError('File manifest mismatch')
    return files


def download(url, path):
    if not MEDIA_RE.fullmatch(url):
        raise ValueError('Media must be a media-* release asset in regalumd/homepage')
    request = urllib.request.Request(url, headers={'User-Agent': 'regal-homepage-builder'})
    with urllib.request.urlopen(request, timeout=60) as response, path.open('wb') as f:
        size = 0
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_FILE:
                raise ValueError('Media file exceeds 200 MiB')
            f.write(chunk)


def build(source, output, release, media_source=None):
    if not RELEASE_RE.fullmatch(release):
        raise ValueError('Invalid release identifier')
    source, output = Path(source).resolve(), Path(output).resolve()
    if output == source or not output.is_relative_to(source / 'dist'):
        raise ValueError('Build output must be inside the repository dist directory')
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    candidates = [p for p in source.iterdir() if p.is_file() and allowed(p.name)]
    for directory in DIRECTORIES:
        folder = source / directory
        if folder.is_symlink():
            raise ValueError('Symlink directory rejected: ' + directory)
        if folder.is_dir():
            candidates.extend(folder.rglob('*'))
    for p in candidates:
        if p.is_symlink():
            raise ValueError('Symlink rejected: ' + str(p))
        if p.is_dir():
            continue
        name = p.relative_to(source).as_posix()
        if not allowed(name):
            raise ValueError('Unsupported website file: ' + name)
        dest = output / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
    media = json.loads((source / 'media.json').read_text())
    for name, url in media.items():
        if not allowed(name) or not name.startswith('video/') or not MEDIA_RE.fullmatch(url):
            raise ValueError('Invalid media entry: ' + name)
        if (source / name).exists():
            raise ValueError('Remove duplicate local video or its media.json entry: ' + name)
        dest = output / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if media_source:
            shutil.copyfile(Path(media_source) / PurePosixPath(name).name, dest)
        else:
            download(url, dest)
    (output / 'release.json').write_text(json.dumps({'release': release}) + '\n')
    files = validate(output)
    (output / 'manifest.json').write_text(json.dumps({n: digest(p) for n, p in sorted(files.items())}, indent=2) + '\n')
    validate(output, release)
    archive = output.parent / 'site.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        for p in sorted(output.rglob('*')):
            if p.is_file():
                tar.add(p, arcname=p.relative_to(output).as_posix(), recursive=False)
    checksum = digest(archive)
    (output.parent / 'site.sha256').write_text(checksum + '  site.tar.gz\n')
    print(json.dumps({'release': release, 'sha256': checksum, 'files': len(files) + 1}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default='.')
    parser.add_argument('--output', default='dist/site')
    parser.add_argument('--release', required=True)
    parser.add_argument('--media-source', help='Local media directory, for administrator migration only')
    args = parser.parse_args()
    build(args.source, args.output, args.release, args.media_source)

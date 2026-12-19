#!/usr/bin/env python3
"""Prepare an artifact or select an existing artifact, without AWS access."""
import os
import re
import subprocess
from pathlib import Path
import importlib.util

spec = importlib.util.spec_from_file_location('site_rules', Path(__file__).with_name('site.py'))
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


def gh(*args):
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True).stdout


def main():
    operation = os.environ['OPERATION']
    release = checksum = ''
    if operation == 'publish':
        release = os.environ['NEW_RELEASE']
        rules.build('.', 'dist/site', release)
        checksum = Path('dist/site.sha256').read_text().split()[0]
        notes = Path('dist/release-notes.md')
        notes.write_text('Validated REGAL website artifact.\n\nSource commit: ' + os.environ['GITHUB_SHA'] + '\n\nThis release being present does not mean production deployment has completed. Check the Actions run.\n')
        gh('release', 'create', release, 'dist/site.tar.gz', 'dist/site.sha256',
           '--repo', 'regalumd/homepage', '--target', os.environ['GITHUB_SHA'],
           '--title', release, '--notes-file', str(notes), '--latest=false')
    elif operation == 'redeploy':
        release = os.environ.get('SELECTED_RELEASE', '')
        if not rules.RELEASE_RE.fullmatch(release):
            raise ValueError('Paste a complete site-... release tag from a successful deployment')
        Path('dist').mkdir(exist_ok=True)
        gh('release', 'download', release, '--repo', 'regalumd/homepage', '--pattern', 'site.sha256', '--dir', 'dist')
        contents = Path('dist/site.sha256').read_text()
        if not re.fullmatch(r'[0-9a-f]{64}  site\.tar\.gz\n', contents):
            raise ValueError('Invalid release checksum file')
        checksum = contents.split()[0]
    elif operation != 'rollback':
        raise ValueError('Unknown deployment operation')
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        f.write(f'operation={operation}\nrelease={release}\nchecksum={checksum}\n')
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as f:
        f.write(f'### Prepared website operation\n\nOperation: {operation}\n\nRelease: `{release or "previous successful release"}`\n')


if __name__ == '__main__':
    main()

import importlib.util
import io
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


rules = module('site_rules', REPO / 'scripts/site.py')
deploy = module('website_deploy', REPO / 'ops/deploy.py')
A = 'site-' + 'a' * 40 + '-1-1'
B = 'site-' + 'b' * 40 + '-2-1'
C = 'site-' + 'c' * 40 + '-3-1'


class WebsiteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.source = self.base / 'source'
        self.source.mkdir()
        for name in rules.REQUIRED:
            (self.source / name).write_text('<!doctype html><html><head><title>REGAL</title><link href="lab.css" rel="stylesheet"></head><body>Hello</body></html>' if name.endswith('.html') else 'body {color: black;}')
        (self.source / 'media.json').write_text('{}')
        self.root = self.base / 'server'
        for name in ['releases', 'records', 'staging']:
            (self.root / name).mkdir(parents=True)
        self.build(A)
        shutil.copytree(self.source / 'dist/site', self.root / 'releases' / A)
        (self.root / 'current').symlink_to('releases/' + A)
        deploy.atomic_json(self.root / 'records' / (A + '.json'), {'checksum': self.checksum(), 'successful': True})
        deploy.atomic_json(self.root / 'history.json', [A])

    def tearDown(self):
        self.temp.cleanup()

    def build(self, release):
        rules.build(self.source, self.source / 'dist/site', release)

    def checksum(self):
        return rules.digest(self.source / 'dist/site.tar.gz')

    def activate(self, release=B):
        self.build(release)
        with patch.object(deploy, 'fetch', side_effect=lambda r, c, p: shutil.copyfile(self.source / 'dist/site.tar.gz', p)):
            deploy.begin(self.root, release, self.checksum())

    def test_website_only_packaging(self):
        (self.source / '.env').write_text('SECRET=not-for-publication')
        (self.source / 'ops').mkdir()
        (self.source / 'ops/password.txt').write_text('not-a-website-file')
        self.build(B)
        files = rules.validate(self.source / 'dist/site', B)
        self.assertEqual(set(files), rules.REQUIRED | {'release.json', 'manifest.json'})

    def test_missing_link_fails_build(self):
        (self.source / 'index.html').write_text('<!doctype html><title>REGAL</title><img src="images/missing.png">')
        with self.assertRaisesRegex(ValueError, 'missing local file'):
            self.build(B)
        self.assertEqual(deploy.active(self.root), A)

    def test_symlink_source_rejected(self):
        (self.source / 'assets').symlink_to(self.base, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'Symlink'):
            self.build(B)

    def test_archive_traversal_research_paths_and_links_rejected(self):
        for name, kind in [('../outside.html', tarfile.REGTYPE), ('/absolute.html', tarfile.REGTYPE), ('eve/index.html', tarfile.REGTYPE), ('assets/link.png', tarfile.SYMTYPE), ('assets/hard.png', tarfile.LNKTYPE)]:
            with self.subTest(name=name):
                archive = self.base / 'bad.tar.gz'
                with tarfile.open(archive, 'w:gz') as tar:
                    item = tarfile.TarInfo(name)
                    item.type = kind
                    item.linkname = '/etc/passwd'
                    item.size = 1 if kind == tarfile.REGTYPE else 0
                    tar.addfile(item, io.BytesIO(b'x'))
                dest = self.base / 'extract'
                dest.mkdir(exist_ok=True)
                with self.assertRaises(ValueError):
                    deploy.extract(archive, dest)
                self.assertEqual(deploy.active(self.root), A)

    def test_duplicate_archive_path_rejected(self):
        archive = self.base / 'duplicate.tar.gz'
        with tarfile.open(archive, 'w:gz') as tar:
            for _ in range(2):
                item = tarfile.TarInfo('index.html')
                item.size = 1
                tar.addfile(item, io.BytesIO(b'x'))
        dest = self.base / 'extract'
        dest.mkdir()
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            deploy.extract(archive, dest)

    def test_checksum_failure_preserves_current(self):
        with patch.object(deploy.urllib.request, 'urlopen', return_value=io.BytesIO(b'corrupt download')):
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                deploy.begin(self.root, B, '0' * 64)
        self.assertEqual(deploy.active(self.root), A)
        self.assertFalse((self.root / 'pending.json').exists())

    def test_manifest_detects_changed_file(self):
        (self.source / 'dist/site/index.html').write_text('<!doctype html><title>Modified</title>')
        with self.assertRaisesRegex(ValueError, 'manifest mismatch'):
            rules.validate(self.source / 'dist/site', A)

    def test_activation_confirmation_and_manual_rollback(self):
        self.activate()
        self.assertEqual(deploy.active(self.root), B)
        self.assertTrue((self.root / 'pending.json').exists())
        deploy.confirm(self.root, B)
        self.assertFalse((self.root / 'pending.json').exists())
        self.assertEqual(deploy.previous(self.root), A)
        checksum = deploy.read_json(self.root / 'records' / (A + '.json'))['checksum']
        deploy.begin(self.root, A, checksum)
        deploy.confirm(self.root, A)
        self.assertEqual(deploy.active(self.root), A)

    def test_interrupted_activation_recovers(self):
        self.activate()
        deploy.recover(self.root, now=10**12)
        self.assertEqual(deploy.active(self.root), A)
        self.assertFalse((self.root / 'pending.json').exists())

    def test_pending_transaction_blocks_overlapping_activation(self):
        self.activate()
        with self.assertRaisesRegex(ValueError, 'waiting for confirmation'):
            deploy.begin(self.root, C, '0' * 64)
        self.assertEqual(deploy.active(self.root), B)

    def test_abort_does_not_revert_another_release(self):
        self.activate()
        deploy.rollback(self.root, C)
        self.assertEqual(deploy.active(self.root), B)
        deploy.rollback(self.root, B)
        self.assertEqual(deploy.active(self.root), A)

    def test_disk_full_preserves_current(self):
        with patch.object(deploy.shutil, 'disk_usage', return_value=shutil._ntuple_diskusage(100, 99, 1)):
            with self.assertRaisesRegex(ValueError, 'disk space'):
                deploy.begin(self.root, B, '0' * 64)
        self.assertEqual(deploy.active(self.root), A)

    def test_remote_media_url_restricted(self):
        (self.source / 'media.json').write_text('{"video/a.mp4":"http://169.254.169.254/latest/meta-data/"}')
        with self.assertRaisesRegex(ValueError, 'Invalid media'):
            self.build(B)


if __name__ == '__main__':
    unittest.main()

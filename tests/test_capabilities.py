"""Exercise real Git plumbing against a disposable file-only remote."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lk_capabilities as capabilities  # noqa: E402


REPO = 'https://github.com/example/tools.git'
BINARY = b'a\0b\n\xff\r\n'
RUN = subprocess.run


class CapabilitiesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.catalog = root / 'catalog'
        self.catalog.mkdir()
        self.cache = root / 'cache'
        self.remote = root / 'remote.git'
        self.remote.mkdir()
        self.git('init', '--bare', '--quiet', '--template=')
        self.git('config', 'uploadpack.allowFilter', 'true')
        self.git('config', 'uploadpack.allowAnySHA1InWant', 'true')
        self.ref = self.snapshot({
            'SKILL.md': b'whole repo',
            'other': b'unrelated',
            'skills': {
                'one': {'SKILL.md': b'one', 'data': {'asset.bin': BINARY},
                        'run.sh': ('100755', b'#!/bin/sh\nexit 42\n')},
                'two': {'SKILL.md': b'two', 'copy.bin': BINARY},
            },
        })
        self.calls = []
        self.fetched_blobs = []
        redirect = patch.object(subprocess, 'run', self.local_git)
        redirect.start()
        self.addCleanup(redirect.stop)

    def git(self, *args, data=b''):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='file')
        return RUN(['git', *args], input=data, cwd=self.remote, env=env, check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip()

    def snapshot(self, files):
        # Build objects directly, including modes that need no host symlink support.
        def tree(entries):
            rows = []
            for name, value in entries.items():
                if isinstance(value, dict):
                    mode, kind, oid = '040000', 'tree', tree(value)
                else:
                    mode, data = value if isinstance(value, tuple) else ('100644', value)
                    kind, oid = 'blob', self.git('hash-object', '-w', '--stdin', data=data)
                rows.append(f'{mode} {kind} {oid}\t{name}\n')
            return self.git('mktree', data=''.join(rows).encode())

        who = 'Test <test@example.org> 1234567890 +0000'
        body = f'tree {tree(files)}\nauthor {who}\ncommitter {who}\n\nfixture\n'
        return self.git('hash-object', '-w', '-t', 'commit', '--stdin', data=body.encode())

    def local_git(self, args, **kwargs):
        self.assertEqual(args[0], 'git')
        env = kwargs['env']
        self.assertEqual(env['GIT_ALLOW_PROTOCOL'], 'https')
        self.assertEqual(env['GIT_CONFIG_NOSYSTEM'], '1')
        self.assertNotIn('GIT_DIR', env)
        self.assertNotIn('GIT_CONFIG_COUNT', env)
        self.calls.append((args, kwargs.get('input')))
        # Test-only rewrite. Even unexpected Git remotes cannot reach the network.
        kwargs['env'] = dict(env, GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_COUNT='1',
                             GIT_CONFIG_KEY_0=f'url.{self.remote.as_uri()}.insteadOf',
                             GIT_CONFIG_VALUE_0=REPO)
        result = RUN(args, **kwargs)
        if 'fetch' in args:
            objects = RUN(['git', 'cat-file', '--batch-all-objects', '--batch-check'],
                          cwd=kwargs['cwd'], env=kwargs['env'], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.fetched_blobs.append({row.split()[0] for row in objects.stdout.decode().splitlines()
                                       if row.split()[1] == 'blob'})
        return result

    def spec(self, name='one', **changes):
        return dict({'name': name, 'repo': REPO, 'subpath': 'skills/' + name,
                     'ref': self.ref}, **changes)

    def write(self, *skills, **extra):
        (self.catalog / 'external.json').write_text(
            json.dumps(dict(extra, skills=skills)), encoding='utf-8')

    def install(self):
        return capabilities.install(self.catalog, self.cache)

    def test_empty(self):
        for absent in (True, False):
            if not absent:
                self.write()
            result = self.install()
            self.assertIsInstance(result, Path)
            self.assertEqual(list(result.iterdir()), [])
        self.assertFalse(self.calls)

    def test_selected_blobs_batched_once_per_revision(self):
        self.write(self.spec(), self.spec('two'))
        with patch.dict(os.environ, GIT_DIR='wrong', GIT_CONFIG_COUNT='999'), \
                patch.object(capabilities, '_CHUNK', 2):
            result = self.install()
        self.assertEqual((result / 'one/SKILL.md').read_bytes(), b'one')
        self.assertEqual((result / 'two/SKILL.md').read_bytes(), b'two')
        self.assertEqual((result / 'one/data/asset.bin').read_bytes(), BINARY)
        self.assertEqual((result / 'two/copy.bin').read_bytes(), BINARY)
        self.assertFalse((result / 'one/run.sh').stat().st_mode & 0o111)
        self.assertFalse((result / 'one/other').exists())
        fetches = [(cmd, data) for cmd, data in self.calls if 'fetch' in cmd]
        self.assertEqual(len(fetches), 2)
        first, batch = fetches
        for arg in ('--filter=blob:none', '--depth=1', '--no-tags', self.ref):
            self.assertIn(arg, first[0])
        self.assertIn('--stdin', batch[0])
        ids = batch[1].decode().splitlines()
        self.assertCountEqual(ids, [self.git('hash-object', '--stdin', data=data)
                                   for data in (b'one', b'two', BINARY, b'#!/bin/sh\nexit 42\n')])
        self.assertEqual(self.fetched_blobs, [set(), set(ids)])
        self.assertEqual(sum('--batch' in cmd for cmd, _ in self.calls), 1)

    def test_root_and_pinned_revision(self):
        newer = self.snapshot({'SKILL.md': b'newer'})
        self.git('update-ref', 'refs/heads/main', newer)
        self.write(self.spec(subpath='.', ref=self.ref.upper()))
        result = self.install()
        self.assertEqual((result / 'one/SKILL.md').read_bytes(), b'whole repo')
        self.assertEqual((result / 'one/skills/two/copy.bin').read_bytes(), BINARY)
        self.assertFalse((result / 'one/.git').exists())

    def test_exclusions_change_cache(self):
        self.write(self.spec(), self.spec('two'), {'name': 'private', 'local_only': True},
                   {'name': 'local', 'localOnly': True})
        policy = self.catalog / 'global.json'
        policy.write_text('{"exclude":["two"]}', encoding='utf-8')
        first = self.install()
        self.assertEqual([p.name for p in first.iterdir()], ['one'])
        policy.write_text('{"exclude":["one","two"]}', encoding='utf-8')
        self.calls.clear()
        self.assertEqual(list(self.install().iterdir()), [])
        self.assertFalse(self.calls)
        self.assertTrue((first / 'one/SKILL.md').is_file())

    def test_whole_manifest_and_overlay_cache_key(self):
        self.write(self.spec())
        first = self.install()
        self.write(self.spec(), revision=2)
        second = self.install()
        self.assertNotEqual(first, second)
        overlay = self.catalog / 'overlays/one.md'
        overlay.parent.mkdir()
        overlay.write_bytes(b'local\r\n')
        third = self.install()
        self.calls.clear()
        self.assertEqual(third, self.install())
        self.assertFalse(self.calls)
        overlay.write_bytes(b'changed')
        fourth = self.install()
        self.assertNotEqual(third, fourth)
        self.assertFalse((first / 'one/LOCAL.md').exists())
        self.assertEqual((third / 'one/LOCAL.md').read_bytes(), b'local\r\n')
        self.assertEqual((fourth / 'one/LOCAL.md').read_bytes(), b'changed')
        (fourth / 'one/data/asset.bin').unlink()
        self.assertEqual(fourth, self.install())
        self.assertEqual((fourth / 'one/data/asset.bin').read_bytes(), BINARY)

    def test_invalid_entries_fail_before_git(self):
        for field, values in {
            'repo': ['file:///tmp/test', 'http://github.com/a/b', 'https://github.com.evil/a/b',
                     'https://github.com@evil/a/b', REPO + '?q', REPO + '\n', REPO + '/..',
                     'https://github.com/example/..', 'https://github.com/example/.git'],
            'name': ['../x', 'x/y', '.git', 'NUL', 'ONE'],
            'subpath': ['..', '/abs', 'foo/../bar', 'foo//bar', 'C:\\temp', 'a/.git', ':(glob)*'],
            'ref': ['main', '--help', '0' * 39, 'g' * 40, self.ref + '\n'],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    self.write(self.spec(), dict(self.spec('two'), **{field: value}))
                    with self.assertRaises(ValueError):
                        self.install()
        self.assertFalse(self.calls)

    def test_invalid_catalog_shape(self):
        for value in ([], {}, {'skills': {}}, {'skills': [None]}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                (self.catalog / 'external.json').write_text(json.dumps(value), encoding='utf-8')
                self.install()
        self.write(self.spec())
        (self.catalog / 'global.json').write_text('{"exclude":"one"}', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(self.calls)

    def test_unsafe_or_incomplete_tree_rejected_before_blob_fetch(self):
        for entries in ({'SKILL.md': b'ok', 'bad': ('120000', b'../outside')},
                        {'SKILL.md': b'ok', 'bad\\file': b'no'},
                        {'SKILL.md': b'ok', 'CON': b'no'}, {'README': b'missing'}):
            with self.subTest(entries=entries):
                ref = self.snapshot(entries)
                self.write(self.spec(subpath='.', ref=ref))
                with self.assertRaises(ValueError):
                    self.install()
                self.assertFalse(any('--stdin' in cmd for cmd, _ in self.calls))
                self.assertEqual(list(self.cache.iterdir()), [])

    def test_blob_ref_is_not_a_commit(self):
        oid = self.git('hash-object', '-w', '--stdin', data=b'one')
        self.write(self.spec(ref=oid))
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(any('ls-tree' in cmd for cmd, _ in self.calls))

    def test_overlay_does_not_overwrite_upstream(self):
        ref = self.snapshot({'SKILL.md': b'ok', 'LOCAL.md': b'upstream'})
        self.write(self.spec(subpath='.', ref=ref))
        (self.catalog / 'overlays').mkdir()
        (self.catalog / 'overlays/one.md').write_bytes(b'local')
        with self.assertRaisesRegex(ValueError, 'LOCAL.md'):
            self.install()
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_truncated_batch_not_published(self):
        self.write(self.spec())

        def truncate(args, **kwargs):
            result = self.local_git(args, **kwargs)
            if '--batch' in args:
                stream = kwargs['stdout']
                stream.truncate(stream.tell() - 1)
            return result

        with patch.object(subprocess, 'run', truncate), self.assertRaises(ValueError):
            self.install()
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_manifest_overlay_and_cache_links_rejected(self):
        self.write(self.spec())
        result = self.install()
        outside = self.catalog / 'outside'
        outside.write_bytes(b'private')
        overlay = self.catalog / 'overlays/one.md'
        overlay.parent.mkdir()
        for file in (overlay, result / 'one/SKILL.md', self.catalog / 'external.json'):
            if file.exists():
                file.unlink()
            try:
                file.symlink_to(outside)
            except OSError as exc:
                self.skipTest(str(exc))
            with self.assertRaises(ValueError):
                self.install()
            file.unlink()
        self.assertEqual(outside.read_bytes(), b'private')

    def test_failed_later_revision_preserves_previous_batch(self):
        self.write(self.spec())
        first = self.install()
        before = set(self.cache.iterdir())
        self.write(self.spec(), self.spec('two', ref='1' * 40))
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(set(self.cache.iterdir()), before)
        self.assertEqual((first / 'one/SKILL.md').read_bytes(), b'one')
        self.write(self.spec())
        self.calls.clear()
        self.assertEqual(self.install(), first)
        self.assertFalse(self.calls)

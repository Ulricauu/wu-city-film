"""Offline recovery tests. Only the PNG reader is mocked during import."""
from contextlib import chdir, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import plan


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(os, 'environ', {}))
        Path('research').mkdir()
        self.folder = Path('incoming').absolute()
        self.folder.mkdir()
        plan.save('.city-film.json', {'version': 2, 'city': '南宁', 'output': '261201-city-南宁-01.mp4'})
        self.brief = plan.blank('南宁')
        self.brief['sources']['A'] = dict(url='https://www.nanning.gov.cn/', title='测试', fact='测试')
        for shot in self.brief['shots']:
            shot.update(name=str(shot['id']), subject=f"subject {shot['id']}", contour='arc', sources=['A'])
        plan.save('brief.json', self.brief)
        reader = self.enterContext(patch('PIL.Image.open'))
        self.png = reader.return_value.__enter__.return_value
        self.png.format, self.png.width, self.png.height = 'PNG', 1280, 720

    def test_incomplete_research_is_reported_without_writes(self):
        plan.save('brief.json', plan.blank('南宁'))
        before = Path('brief.json').read_bytes()
        self.assertTrue(plan.status()['brief_error'])
        self.assertEqual(Path('brief.json').read_bytes(), before)
        self.assertFalse(Path('image-tasks.json').exists())

    def test_pending_prompts_without_credentials(self):
        state = plan.status()
        self.assertIsNone(state['brief_error'])
        self.assertEqual(state['refresh'], list(range(1, 39)))
        plan.prompts()
        tasks = plan.read('image-tasks.json')['pending']
        self.assertEqual([task['id'] for task in tasks], list(range(1, 39)))
        for task in tasks:
            self.assertEqual(task['filename'], f"{task['id']:02}.png")
            saved = (plan.location(task['id']) / 'prompt.txt').read_text('utf8')
            self.assertEqual(task['prompt'].strip(), saved.strip())

    def test_batch_resume_keeps_valid_stills(self):
        plan.prompts()
        first = self.folder / '01.png'
        first.write_bytes(b'first')
        plan.ingest_folder(self.folder)
        first.write_bytes(b'unrelated replacement')
        (self.folder / '38.png').write_bytes(b'last')
        plan.ingest_folder(self.folder)
        plan.ingest_folder(self.folder)
        self.assertEqual((plan.location(1) / 'still.png').read_bytes(), b'first')
        state = plan.status()
        self.assertEqual(state['ready'], [1, 38])
        self.assertEqual(state['missing'], list(range(2, 38)))
        self.assertEqual([t['id'] for t in plan.read('image-tasks.json')['pending']], state['missing'])

    def test_changed_brief_invalidates_one_shot_before_prompts(self):
        plan.prompts()
        for i in (1, 2):
            (self.folder / f'{i:02}.png').write_bytes(str(i).encode())
        plan.ingest_folder(self.folder)
        self.brief['shots'][0]['subject'] = 'revised subject'
        plan.save('brief.json', self.brief)
        state = plan.status()
        self.assertEqual(state['refresh'], [1])
        self.assertEqual(state['stale'], [1])
        self.assertEqual(state['ready'], [2])
        plan.prompts()
        (self.folder / '01.png').write_bytes(b'new still')
        plan.ingest_folder(self.folder)
        self.assertEqual(plan.status()['ready'], [1, 2])
        self.assertEqual(next((plan.location(1) / 'versions').glob('*/still.png')).read_bytes(), b'1')

    def test_changed_image_needs_no_prompt_refresh(self):
        plan.prompts()
        (self.folder / '03.png').write_bytes(b'original')
        plan.ingest_folder(self.folder)
        (plan.location(3) / 'still.png').write_bytes(b'changed outside the importer')
        state = plan.status()
        self.assertEqual(state['stale'], [3])
        self.assertEqual(state['refresh'], [])
        self.assertEqual(state['ready'], [])

    def test_bad_image_does_not_count_as_complete(self):
        plan.prompts()
        (self.folder / '01.png').write_bytes(b'too small')
        self.png.width = 640
        with self.assertRaises(ValueError):
            plan.ingest_folder(self.folder)
        self.assertIn(1, plan.status()['missing'])
        self.assertFalse((plan.location(1) / 'still.png').exists())

    def test_invalid_batch_keeps_progress_unchanged(self):
        plan.prompts()
        original = Path('image-tasks.json').read_bytes()
        (self.folder / '01.png').write_bytes(b'first')
        (self.folder / '02.png').write_bytes(b'bad')
        self.png.verify.side_effect = [None, OSError('broken image')]
        with self.assertRaises(OSError):
            plan.ingest_folder(self.folder)
        self.assertFalse((plan.location(1) / 'still.png').exists())
        self.assertEqual(Path('image-tasks.json').read_bytes(), original)

    def test_damaged_record_is_isolated_to_one_shot(self):
        plan.prompts()
        for i in (1, 2):
            (self.folder / f'{i:02}.png').write_bytes(str(i).encode())
        plan.ingest_folder(self.folder)
        (plan.location(1) / 'source.json').write_text('{', encoding='utf8')
        state = plan.status()
        self.assertEqual(state['stale'], [1])
        self.assertEqual(state['ready'], [2])


class StatusCommandTests(unittest.TestCase):
    def test_status_without_site_packages(self):
        with TemporaryDirectory() as temp:
            job = Path(temp)
            music = job / 'sound/music.m4a'
            music.parent.mkdir()
            music.touch()  # Only the recorded checksum is needed for status.
            plan.save(job / '.city-film.json', dict(city='南宁', version=2,
                      output='261201-city-南宁-01.mp4', audio_sha256=plan.digest(music)))
            plan.save(job / 'brief.json', plan.blank('南宁'))
            out = subprocess.check_output([sys.executable, '-S', '-B', str(plan.BASE / 'scripts/city.py'),
                                          'status', '--job', str(job), '--json'])
            state = json.loads(out)
            self.assertEqual(state['next_step'], 'brief')
            self.assertEqual(len(state['missing']), 38)
            self.assertFalse((job / 'image-tasks.json').exists())


if __name__ == '__main__':
    unittest.main()

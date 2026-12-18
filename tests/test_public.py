"""Public distribution checks. No network access or image generation required."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / 'scripts'))
import plan
from extras import platform_copy
from report import render


class ContractTests(unittest.TestCase):
    def test_timeline(self):
        plan.check_template()
        self.assertEqual(len(plan.CUTS), 39)
        self.assertEqual(plan.CUTS[-2:], [400, 502])
        self.assertEqual(plan.clock(417), '00:00:16,680')
        self.assertEqual(plan.clock(502), '00:00:20,080')
        self.assertEqual(len(plan.blank('成都')['shots']), 38)

    def test_no_bundled_recordings(self):
        for name in ('guide.mp4', 'guide.jpg', 'original.m4a'):
            self.assertFalse((HERE / 'assets' / name).exists())

    def test_city_validation(self):
        self.assertEqual(plan.city_name(' 杭州富阳 '), '杭州富阳')
        for invalid in ('', '..', '../job', 'a\\b', 'a:b'):
            with self.assertRaises(ValueError):
                plan.city_name(invalid)

    def test_escaping_and_title_limits(self):
        attempt = '</script><img src=x>'
        self.assertNotIn(attempt, render({'name': attempt}))
        spec = {'douyin': {'titles': ['A' * 30], 'body': '示例'},
                'xiaohongshu': {'titles': ['城' * 19 + '。'], 'body': '示例'}}
        self.assertEqual(platform_copy(spec)[1]['xiaohongshu'], [20])
        spec['xiaohongshu']['titles'][0] += ' '
        with self.assertRaises(ValueError):
            platform_copy(spec)

    @unittest.skipUnless(os.environ.get('WU_TEST_MEDIA') == '1', 'set WU_TEST_MEDIA=1 for init')
    def test_bundled_score_and_diagrams(self):
        import av
        tool = HERE / 'scripts' / 'city.py'
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable, '-B', str(tool), 'init', '成都',
                            '--root', folder], cwd=folder, check=True)
            job, = Path(folder).iterdir()
            meta = json.loads((job / '.city-film.json').read_text('utf8'))
            self.assertEqual(len(list((job / 'video_clips').glob('???.jpg'))), 502)
            self.assertTrue((job / 'video_clips' / 'shots.jpg').is_file())
            music = job / 'sound' / 'music.m4a'
            self.assertEqual(meta['audio_sha256'], plan.digest(music))
            with av.open(str(music)) as media:
                stream = media.streams.audio[0]
                self.assertEqual((stream.channels, stream.rate), (2, 48000))
                self.assertAlmostEqual(float(stream.duration * stream.time_base), 20.096, places=4)


if __name__ == '__main__':
    unittest.main()

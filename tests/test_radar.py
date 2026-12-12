import unittest, tempfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET
from radar import *
class TestRadar(unittest.TestCase):
    def test_archive(self):
        d=soup('<a href="/playlists/shows/123">Playlist</a><a href="https://wfmu.org/playlists/shows/123">Playlist</a><a href="/playlists/SN">Show</a>')
        self.assertEqual(len(showlinks(d)),1)
    def test_show(self):
        d=soup('<h2>Surface Noise: Playlist from December 7, 2026</h2><table><tr><th>Artist</th><th>Track</th><th>Album</th><th>Label</th><th>Year</th><th>New * / Special ***</th></tr><tr><td>Artist A</td><td>Song A</td><td>Album A</td><td>Label</td><td>2026</td><td>*</td></tr><tr><td></td><td>Talk</td><td></td></tr></table>')
        r=parse_show(d,ARCHIVE); self.assertEqual(len(r),1); self.assertTrue(r[0]['new']); self.assertEqual(r[0]['date'][:10],'2026-12-07')
    def test_editorial(self):
        d=soup('<h2>Heavy Airplay</h2><ul><li>ARTIST A - Album A (Label)</li></ul>'); self.assertEqual(parse_editorial(d,HEAVY,'heavy-official')[0]['album'],'Album A')
        d=soup('<ol><li><a>Artist A</a> - Album A (Label)<ul><li>Review text</li></ul></li></ol>'); self.assertEqual(len(parse_editorial(d,OLD,'old-bin')),1)
        d=soup('<b>ARTIST A / Album A (Label)</b>'); self.assertEqual(len(parse_editorial(d,BINS,'new-bin')),1)
    def test_render(self):
        now=datetime(2026,12,12,tzinfo=timezone.utc); r=entry('Artist A','Album & A','playlist',ARCHIVE,now.isoformat(),new=True,track='Song',show='Test'); s={'pages':{'x':{'rows':[r,r]}},'editorial':{'y':[entry('ARTIST A','Album & A','heavy-official',HEAVY)]}}
        a=aggregate(s,now); self.assertEqual(len(a),1); self.assertEqual(a[0]['plays'],2)
        with tempfile.TemporaryDirectory() as d:
            status=render(a,s,Path(d),'https://example.org/radar',now,[]); root=ET.parse(Path(d)/'wfmu-all.xml'); self.assertEqual(len(root.findall('.//item')),1); self.assertIn('Apple Music',root.find('.//item/description').text); self.assertEqual(status['feed_items']['wfmu-heavy.xml'],1)
if __name__=='__main__': unittest.main()

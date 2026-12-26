from tests.pg_fixture import isolate
from datetime import datetime, date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import paper_digest as d


class DailyTests(unittest.TestCase):
    def test_clock(self):
        cfg=d.Settings()
        now=datetime(2026,12,25,8,15)
        self.assertEqual(datetime.fromtimestamp(d.next_time(cfg,now)).hour,9)
        self.assertEqual(datetime.fromtimestamp(d.next_time(cfg,now,3)).day,28)

    def test_listing(self):
        page="""<h3>Thu, 24 Dec 2026 (showing 1 of 1 entries )</h3>
        <dt><a href="/abs/2612.12345">Test</a></dt>
        <dd><div class="list-title"><span>Title:</span>Vision-and-Language Navigation</div></dd>"""
        parsed=d.parse_listing(page,d.Settings().keywords,'cs.RO')
        self.assertIn('2612.12345',parsed[date(2026,12,24)])
        self.assertFalse(d.matches('Object navigation in houses',d.Settings().keywords))
        with self.assertRaises(ValueError):
            d.parse_listing(page.replace("of 1","of 2"),'VLN','cs.RO')

    def test_daily(self):
        isolate(self)
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,'ROOT',Path(tmp)), \
                patch.object(d,'request',return_value=''),patch.object(d,'parse_listing') as listing, \
                patch.object(d,'enrich') as enrich,patch.object(d,'summarize',return_value='导读') as model:
            now=datetime(2026,12,25,9,0)
            p=dict(paper='2612.12345',title='VLN',category='cs.RO',cross=False)
            listing.return_value={date(2026,12,24):{p['paper']:p},date(2026,12,25):{}}
            enrich.return_value=dict(**p,version=1,published='2026-12-23',authors=['Author'],
                                     abstract='Test.',kind='首版')
            cfg=d.Settings(ai=True)
            d.process(cfg,None,now)
            d.process(cfg,'2026-12-24',now)
            self.assertEqual(len(d.index()['issues']),1)
            self.assertEqual(d.report(1)['summary'],'导读')
            self.assertEqual(model.call_count,1)
            self.assertEqual(enrich.call_count,1)
            d.process(cfg,'2026-12-24',datetime(2026,12,26,9,0))
            latest=d.index()['issues'][0]
            self.assertEqual(latest['day'],'2026-12-25')
            self.assertEqual(d.report(latest['id'])['papers'],[])
            self.assertEqual(model.call_count,1)
            self.assertTrue((Path(tmp)/'2026-12-24-1.md').exists())

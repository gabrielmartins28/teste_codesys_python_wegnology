import csv
import json
from pathlib import Path
import tempfile
import unittest

from thaf import Outbox, flush, CommunicationError, PermanentAPIError
from thaf_report import analyze, generate, timestamp

SETTINGS = {'level_attribute':'nivel_pct','pump_attribute':'bomba_ligada','level_min':0,'level_max':100,'critical_limit':20,'illustrative':True}
ROWS = [
    ['test','2026-12-08T09:00:00-03:00',45,0,'simulado'],
    ['test','2026-12-08T09:05:00-03:00',26,0,'simulado'],
    ['test','2026-12-08T09:10:00-03:00',18,1,'simulado'],
    ['test','2026-12-08T09:15:00-03:00',22,1,'simulado'],
    ['test','2026-12-08T09:20:00-03:00',35,0,'simulado'],
]

class Reports(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def csv(self, rows, headers=None):
        file = self.root/'telemetria.csv'
        with file.open('w',newline='',encoding='utf-8') as stream:
            writer=csv.writer(stream)
            writer.writerow(headers or ['ID','Timestamp','nivel_pct','bomba_ligada','origem'])
            writer.writerows(rows)
        return file

    def test_known_sample(self):
        result=generate(self.csv(ROWS),self.root/'result.html',SETTINGS)
        self.assertEqual((result['valid'],result['minimum'],result['maximum'],result['critical_readings']),(5,18,45,1))
        self.assertFalse(result['rows'][-1][2])
        self.assertEqual(result['rows'][-1][0].isoformat(),'2026-12-08T12:20:00+00:00')

    def test_unsorted_and_duplicate(self):
        result=analyze(self.csv(list(reversed(ROWS))+ROWS[:1]),SETTINGS)
        self.assertEqual(result['valid'],5)
        self.assertEqual(result['quality']['duplicates'],1)
        self.assertFalse(result['rows'][-1][2])

    def test_empty_period(self):
        result=generate(self.csv([]),self.root/'result.html',SETTINGS)
        self.assertEqual(result['valid'],0)
        self.assertIn('Dados insuficientes', (self.root/'result.html').read_text(encoding='utf-8'))

    def test_invalid(self):
        result=analyze(self.csv(ROWS+[['test','2026-12-08T12:00:00Z','nan',1,'simulado'],['test','bad',4,0,'simulado']]),SETTINGS)
        self.assertEqual(result['quality']['invalid'],2)

    def test_missing_attribute(self):
        with self.assertRaisesRegex(ValueError,'Colunas ausentes'):
            analyze(self.csv([],['ID','Timestamp','nivel_pct']),SETTINGS)

    def test_conflicting_duplicate(self):
        conflict=ROWS[0].copy(); conflict[2]=99
        result=analyze(self.csv(ROWS+[conflict]),SETTINGS)
        self.assertEqual(result['valid'],4)
        self.assertEqual(result['quality']['conflicts'],1)

    def test_illustrative_limit_rejects_real(self):
        row=ROWS[0].copy(); row[-1]='real'
        with self.assertRaisesRegex(ValueError,'ilustrativo'):
            generate(self.csv([row]), self.root/'result.html', SETTINGS)

    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            timestamp('2026-12-08T09:00:00')
        self.assertEqual(timestamp('1796731200000').tzinfo.utcoffset(None).total_seconds(),0)

    def test_gap(self):
        result=analyze(self.csv([ROWS[0],ROWS[-1]]),SETTINGS)
        self.assertEqual(result['quality']['gaps'],1)

    def test_real_signals_without_invented_level(self):
        file=self.csv([['test','2026-12-08T12:00:00Z',3.75,5,'real']],['ID','Timestamp','corrente','estado','origem'])
        settings={'mode':'signals','name':'THAF','signals':{'corrente':{'unit':'A'},'estado':{'unit':None}}}
        result=generate(file,self.root/'signals.html',settings)
        self.assertEqual(result['valid'],1)
        html=(self.root/'signals.html').read_text(encoding='utf-8')
        self.assertIn('3.75',html)
        self.assertIn('não foi convertido em nível percentual',html)

    def test_real_signal_conflict_is_discarded(self):
        file=self.csv([['test','2026-12-08T12:00:00Z',3.75,'real'],['test','2026-12-08T12:00:00Z',4,'real']],['ID','Timestamp','corrente','origem'])
        result=generate(file,self.root/'signals.html',{'mode':'signals','signals':{'corrente':{'unit':'A'}}})
        self.assertEqual(result['valid'],0)

class Recovery(unittest.TestCase):
    def test_retry_restart_and_same_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'queue.sqlite'
            payload={'time':'2026-12-08T12:00:00.000Z','data':{'nivel_pct':45}}
            box=Outbox(file); box.add('app','device',payload); box.close()
            box=Outbox(file); self.assertEqual(len(box.pending()),1)
            seen=[]
            def sender(app,device,token,data,timeout):
                seen.append(data)
                if len(seen)==1:
                    raise CommunicationError('temporária')
            self.assertEqual(flush(box,'fake',sender=sender,sleeper=lambda _:None),1)
            self.assertEqual(seen,[payload,payload])
            box.close(); box=Outbox(file)
            box.add('app','device',payload)
            self.assertEqual(box.pending(),[])
            box.close()

    def test_failed_send_remains_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            box=Outbox(Path(tmp)/'queue.sqlite')
            box.add('a','d',{'time':'2026-12-08T12:00:00Z','data':{'x':1}})
            def fail(*args): raise CommunicationError('temporária')
            with self.assertRaises(CommunicationError):
                flush(box,'fake',sender=fail,sleeper=lambda _:None)
            self.assertEqual(len(box.pending()),1)
            box.close()

if __name__=='__main__': unittest.main()

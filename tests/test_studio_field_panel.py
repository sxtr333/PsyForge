from unittest import TestCase
import json
from tools import studio_field_panel as panel

class FieldPanel(TestCase):
    def test_offline_copy(self):
        self.assertEqual(panel.TARGET.read_text(),panel.module())

    def test_confusion_counts(self):
        for key in panel.REPORTS:
            data=json.loads((panel.PUBLIC/(key+'.json')).read_bytes())
            if key=='meeting':
                self.assertEqual(data['n'],sum(g['n'] for g in data['by_kind'].values()))
                for sample in [data['overall'],*data['by_kind'].values()]:
                    for model in sample['models'].values():
                        self.assertEqual(sample['n'],sum(map(sum,model['matrix'])))
                        self.assertAlmostEqual(sample['observed'],sum(model['matrix'][1])/sample['n'])
                continue
            if key=='bc3':
                for row in data['ratings'].values():
                    self.assertEqual(sum(row['counts']),data['quality']['included'])
                for segment in data['chronology'].values():
                    self.assertLessEqual(segment['eligible'],segment['three_days'])
                    for results in segment['scores'].values():
                        for metric in results.values():
                            if metric is not None:
                                self.assertAlmostEqual(metric['personal']-metric['base'],metric['delta'])
                continue
            if key in ('goods','dpg','leaders'):
                for model in data['models'].values():
                    m=model['matrix']
                    self.assertEqual(len(m),3)
                    self.assertEqual(sum(map(sum,m)),data['n'])
                    self.assertAlmostEqual(sum(row[i] for i,row in enumerate(m))/data['n'],model['accuracy'])
                continue
            if key=='confidence':
                c=data['comparisons']['personal']
                self.assertEqual(c['groups'],19)
                self.assertAlmostEqual(data['models']['full']['mse']-data['models']['personal']['mse'],c['delta'])
                self.assertEqual(data['advantage'],max(c['interval']+c['leave_one_out'])<0)
                continue
            n=data['overall']['choices'] if key=='norbury' else data['n']
            matrices=data.get('confusion') or {k:v['matrix'] for k,v in data['models'].items()}
            self.assertEqual(len({sum(m[1]) for m in matrices.values()}),1)
            for k,((tn,fp),(fn,tp)) in matrices.items():
                self.assertEqual(tn+fp+fn+tp,n)
                if key!='norbury':
                    self.assertAlmostEqual((tn+tp)/n,data['models'][k]['accuracy'])

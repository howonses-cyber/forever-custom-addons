import copy, importlib.util, pathlib, unittest
P=pathlib.Path(__file__).resolve().parents[1]/'bis_live_update.py'
if not P.exists(): P=pathlib.Path(__file__).with_name('bis_live_update.py')
sp=importlib.util.spec_from_file_location('sync',P);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
class LiveTests(unittest.TestCase):
    def data(self):
        rows=[];diags=[]
        slots=sorted(m.SLOTS)[:15]
        for j,p in enumerate(sorted(m.PROFILES)):
            c,s=p.split(':');slug={'feral-cat':'feralcat','feral-bear':'feralbear'}.get(s,s)
            for i,slot in enumerate(slots):
                for rank in range(1,11):
                    id=1000+j*200+i*10+rank
                    rows.append(dict(**{'class':c},spec=s,slot=slot,rank=rank,itemId=id,name=f'Item {id}',source='Drop: Test',sourceKo='Drop: Test',status='reference',faction='Both',url=f'https://foreverwow.gg/{c.lower()}/{slug}/pre-raid/',checked='2026-12-01',rankScore=100-rank))
            diags.append({'spec':p,'rows':150,'slots':15})
        doc={'schema':2,'coverage':{'freshProfiles':28},'rows':rows}
        rep={'coverage':{'profiles':28},'profiles':diags,'database':{'matched':len(rows)}}
        old=[dict(r,mode='reference') for r in rows]
        old.append(dict(old[0],mode='guide',tier=1,setOrder=1))
        return doc,rep,old
    def test_full(self):
        d,r,o=self.data();rows=m.validate_snapshot(d,r,o);self.assertEqual(len(rows),4200)
        new=m.merge_rows(rows,o);self.assertEqual(len(new),4201);self.assertEqual(new[-1],o[-1]);self.assertEqual(m.merge_rows(rows,new),new)
    def test_fails_partial(self):
        d,r,o=self.data();d['coverage']['freshProfiles']=27
        with self.assertRaises(ValueError):m.validate_snapshot(d,r,o)
    def test_fails_wrong_host(self):
        d,r,o=self.data();d['rows'][0]['url']='https://example.org/foo'
        with self.assertRaises(ValueError):m.validate_snapshot(d,r,o)
    def test_fails_duplicate(self):
        d,r,o=self.data();d['rows'][1]['rank']=d['rows'][0]['rank']
        with self.assertRaises(ValueError):m.validate_snapshot(d,r,o)
    def test_fails_missing_slot(self):
        d,r,o=self.data();p=m.profile(d['rows'][0]);slot=d['rows'][0]['slot'];d['rows']=[x for x in d['rows'] if not (m.profile(x)==p and x['slot']==slot)]
        with self.assertRaises(ValueError):m.validate_snapshot(d,r,o)
    def test_hold_changed_profile_preserves_records(self):
        d,r,o=self.data();p=m.profile(d['rows'][0]);slot=d['rows'][0]['slot'];d['rows']=[x for x in d['rows'] if not (m.profile(x)==p and x['slot']==slot)]
        held={};fresh=m.validate_snapshot(d,r,o,held);self.assertEqual(set(held),{p});self.assertIn(slot,held[p]['missingSlots'])
        merged=m.merge_rows(fresh,o,held);self.assertEqual([x for x in merged if x['mode']=='reference' and m.profile(x)==p],[x for x in o if x['mode']=='reference' and m.profile(x)==p]);self.assertEqual(merged,m.merge_rows(fresh,merged,held))
    def test_seven_profiles_hold_without_losing_old_rows(self):
        d,r,o=self.data();affected=set(sorted(m.PROFILES)[:7]);slot=sorted(m.SLOTS)[0]
        d['rows']=[x for x in d['rows'] if not (m.profile(x) in affected and x['slot']==slot)]
        held={};fresh=m.validate_snapshot(d,r,o,held);self.assertEqual(set(held),affected)
        merged=m.merge_rows(fresh,o,held);self.assertEqual(len(merged),len(o))
        for p in affected:
            self.assertEqual([x for x in merged if x['mode']=='reference' and m.profile(x)==p],[x for x in o if x['mode']=='reference' and m.profile(x)==p])
    def test_majority_held_rejects_update(self):
        d,r,o=self.data();affected=set(sorted(m.PROFILES)[:15]);slot=sorted(m.SLOTS)[0]
        d['rows']=[x for x in d['rows'] if not (m.profile(x) in affected and x['slot']==slot)]
        with self.assertRaises(ValueError):m.validate_snapshot(d,r,o,{})
    def test_hold_never_accepts_corrupt_rows(self):
        d,r,o=self.data();d['rows'][0]['url']='https://example.org/bad'
        with self.assertRaises(ValueError):m.validate_snapshot(d,r,o,{})
    def test_fails_wrong_database(self):
        d,r,o=self.data();r['database']={'error':'timeout'}
        with self.assertRaises(ValueError):m.validate_snapshot(d,r,o)
    def test_no_timestamp_update(self):
        d,r,o=self.data();a=m.merge_rows(d['rows'],o);b=copy.deepcopy(a);b[0]['checked']='2030-01-01';self.assertEqual(m.semantic(a,{}),m.semantic(b,{}));b[0]['rank']=2;self.assertNotEqual(m.semantic(a,{}),m.semantic(b,{}))
    def test_acquisition_only_update(self):
        d,r,o=self.data();a=m.merge_rows(d['rows'],o);self.assertNotEqual(m.semantic(a,{1000:{'paths':{1:'Vendor'}}}),m.semantic(a,{1000:{'paths':{1:'Drop'}}}))
    def test_exact_name_preservation(self):
        d,r,o=self.data();o[0].update(nameKo='Test Korean',nameKind='verified',sourceKo='Reviewed source',status='locked',phaseUnknown=True);a=m.merge_rows(d['rows'],o);self.assertEqual(a[0]['nameKo'],'Test Korean');self.assertEqual(a[0]['status'],'locked');self.assertEqual(a[0]['sourceKo'],'Reviewed source');d['rows'][0]['name']='Other item';a=m.merge_rows(d['rows'],o);self.assertNotIn('nameKo',a[0]);self.assertEqual(a[-1],o[-1])
    def test_source_changes_do_not_copy_translation(self):
        d,r,o=self.data();o[0]['sourceKo']='Reviewed old source';d['rows'][0]['source']='Vendor: New';d['rows'][0]['sourceKo']='Vendor: New';a=m.merge_rows(d['rows'],o);self.assertEqual(a[0]['sourceKo'],'Vendor: New')
    def test_code_injection_is_literal(self):
        s='x"; os.execute("bad") --\n';out=m.lua_value(s);self.assertEqual(out,'"x\\"; os.execute(\\"bad\\") --\\010"')
if __name__=='__main__':unittest.main()

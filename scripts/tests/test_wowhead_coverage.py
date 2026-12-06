import unittest
from wowhead_coverage import PROFILES,CORE,parse,item_links,slot_of
from bs4 import BeautifulSoup

class CoverageTests(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(PROFILES),28)
        self.assertEqual(len(set(PROFILES.values())),28)
        self.assertTrue(PROFILES['DRUID:feral-cat'].endswith('/feral/bis-gear-dps'))
        self.assertTrue(PROFILES['DRUID:feral-bear'].endswith('/feral/bis-gear-tank'))
    def test_exact_item_links(self):
        cell=BeautifulSoup('<td><a href="/forever/item=12">One</a><a href="/forever/item=13">Two</a><a href="/classic/item=14">Wrong</a><a href="https://example.org/forever/item=15">Wrong</a></td>','html.parser').td
        self.assertEqual([r['itemId'] for r in item_links(cell)],[12,13])
    def test_slot_disambiguation(self):
        self.assertEqual(slot_of('Best in Slot One-Handed Weapons'),'MainHand')
        self.assertEqual(slot_of('Best in Slot Two-Handed Weapons'),'TwoHand')
        self.assertEqual(slot_of('Best in Slot Off-Hands'),'OffHand')
        self.assertEqual(slot_of('Best in Slot Rings'),'Finger')
    def sample(self):
        headings={'Head':'Head','Neck':'Neck','Shoulder':'Shoulders','Back':'Back','Chest':'Chest','Wrist':'Wrist','Hands':'Hands','Waist':'Waist','Legs':'Legs','Feet':'Feet','Finger':'Ring','Trinket':'Trinkets','MainHand':'One-Handed Weapons','Relic':'Relics'}
        rows=['<title>Elemental Shaman DPS Best in Slot Gear - WoW: Forever</title>']
        for i,(slot,h) in enumerate(headings.items(),1):
            rows.append(f'<h3>Best in Slot {h} for Elemental Shaman</h3><table><tr><th>Rank</th><th>Item</th><th>Source</th></tr><tr><td>BiS Technical</td><td><a href="/forever/item={i}">Item {i}</a></td><td>Drop</td></tr></table>')
        rows.append('<table><tr><th>Slot</th><th>Enchant</th><th>Source</th></tr><tr><td>Head</td><td>Enchant</td><td>Quest</td></tr></table>')
        return ''.join(rows)
    def test_complete_synthetic(self):
        r=parse('SHAMAN:elemental',PROFILES['SHAMAN:elemental'],self.sample().encode())
        self.assertEqual(r['status'],'ready_for_review');self.assertEqual(r['rankRows'],14);self.assertEqual(r['items'][0]['grade'],'BiS Technical');self.assertEqual(r['setupRows'],0)
    def test_missing_item_and_wrong_identity(self):
        r=parse('SHAMAN:elemental',PROFILES['SHAMAN:elemental'],self.sample().replace('/forever/item=1"','/classic/item=1"').replace('WoW: Forever','WoW: Classic').encode())
        self.assertEqual(r['status'],'held');self.assertIn('Head',r['missingCoreSlots']);self.assertTrue(r['unresolved']);self.assertIn('page identity mismatch',r['errors'])
    def test_empty_page(self):
        r=parse('SHAMAN:restoration',PROFILES['SHAMAN:restoration'],b'<title>Access denied</title>');self.assertEqual(r['status'],'held');self.assertEqual(r['rankRows'],0)

if __name__=='__main__':unittest.main()

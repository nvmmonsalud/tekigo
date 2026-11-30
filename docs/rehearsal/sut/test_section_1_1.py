import unittest
import section_1_1 as sut

class Intake(unittest.TestCase):
    # 機能ID: 0200501
    def test_new_claim(self):
        store={}
        self.assertEqual(sut.new_claim(store,'register','fake-1',{'添付書類':['synthetic-A']}), {'添付書類':['synthetic-A']})
        value=sut.new_claim(store,'inquire','fake-1'); value['添付書類'].append('external')
        self.assertEqual(sut.new_claim(store,'inquire','fake-1'), {'添付書類':['synthetic-A']})
        self.assertEqual(sut.new_claim(store,'modify','fake-1',{'添付書類':[]}), {'添付書類':[]})
        self.assertIsNone(sut.new_claim(store,'delete','fake-1'))
        with self.assertRaises(KeyError): sut.new_claim(store,'inquire','fake-1')

    # 機能ID: 0200154
    def test_disaster(self):
        store={}
        self.assertEqual(sut.disaster(store,'register','fake-1',{'添付書類':['synthetic-A']}), {'添付書類':['synthetic-A']})
        value=sut.disaster(store,'inquire','fake-1'); value['添付書類'].append('external')
        self.assertEqual(sut.disaster(store,'inquire','fake-1'), {'添付書類':['synthetic-A']})
        self.assertEqual(sut.disaster(store,'modify','fake-1',{'添付書類':[]}), {'添付書類':[]})
        self.assertIsNone(sut.disaster(store,'delete','fake-1'))
        with self.assertRaises(KeyError): sut.disaster(store,'inquire','fake-1')


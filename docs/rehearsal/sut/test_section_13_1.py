import unittest
import section_13_1 as sut

class Intake(unittest.TestCase):
    # 機能ID: 0200504
    def test_annual_return(self):
        store={}
        self.assertEqual(sut.annual_return(store,'register','fake-1',{'添付書類':['synthetic-A']}), {'添付書類':['synthetic-A']})
        value=sut.annual_return(store,'inquire','fake-1'); value['添付書類'].append('external')
        self.assertEqual(sut.annual_return(store,'inquire','fake-1'), {'添付書類':['synthetic-A']})
        self.assertEqual(sut.annual_return(store,'modify','fake-1',{'添付書類':[]}), {'添付書類':[]})
        self.assertIsNone(sut.annual_return(store,'delete','fake-1'))
        with self.assertRaises(KeyError): sut.annual_return(store,'inquire','fake-1')

    # 機能ID: 0200262
    def test_barcode(self):
        self.assertEqual(sut.barcode({'TEST-01':'fake-1'},'TEST-01'), {'received':True,'application_key':'fake-1'})
        with self.assertRaises(ValueError): sut.barcode({},'unknown')


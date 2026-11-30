import unittest
import section_1_2 as sut

class Intake(unittest.TestCase):
    # 機能ID: 0200155
    def test_review(self):
        store={}
        self.assertEqual(sut.review(store,'fake-1',{'審査結果':'取下'}), {'審査結果':'取下'})
        with self.assertRaises(ValueError): sut.review(store,'fake-1',{'審査結果':'認定'})

    # 機能ID: 0200158
    def test_newly_recognized(self):
        self.assertEqual(sut.newly_recognized({'a':{'審査結果':'認定'},'b':{'審査結果':'却下'}}), [{'審査結果':'認定'}])
        self.assertEqual(sut.newly_recognized({}), [])


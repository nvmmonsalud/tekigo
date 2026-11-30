"""Cross-check: the oracle's per-child model vs 児童手当法第6条 transcribed literally as count formulas.

第6条 states the household total from category counts, not per child. These functions transcribe each branch
(pre-reform 第1項第1号イ・ロ; post-reform the table in 第1項第1号) and are compared with the oracle on generated
households in the income-under / no-limit regime. Only the age classification is shared with the oracle."""
import _support  # noqa: F401
import unittest
from datetime import date

from oracle import jidouteate as J


def pre_art6(u, m, j, h):
    """u 三歳未満, m 三歳以上小学校修了前, j 小学校修了後中学校修了前, h 15歳年度末経過 (all 支給要件児童)."""
    if u + m + j == 0:
        return 0  # 第4条第1項第1号: no 中学校修了前の児童, not a 支給要件
    if h == 0:                                   # イ
        if j == 0:                               # (1)
            if m == 0:
                return 15000 * u                 # (i)
            if m <= 2:
                return 15000 * u + 10000 * m     # (ii)
            return 15000 * u + 15000 * m - 10000  # (iii)
        if j == 1:                               # (2)
            if m == 0:
                return 15000 * u + 10000 * j     # (i)
            return 15000 * u + 15000 * m - 5000 + 10000 * j  # (ii)
        return 15000 * u + 15000 * m + 10000 * j  # (3)
    if h == 1:                                   # ロ(1)
        if j == 0:
            return 15000 * u + (15000 * m - 5000 if m else 0)  # (i)
        return 15000 * u + 15000 * m + 10000 * j  # (ii)
    return 15000 * u + 15000 * m + 10000 * j      # ロ(2)


def post_art6(s, o, u, A=15000, B=10000, C=30000):
    """s 第三子以降算定額算定対象者, o 三歳以上支給対象児童, u 三歳未満支給対象児童; A/B/C = 第6条第3項."""
    if o + u == 0:
        return 0
    if s == 0:
        if o == 0:
            return A if u == 1 else A * 2 + C * (u - 2)
        if o == 1:
            return B if u == 0 else B + A + C * (u - 1)
        return B * 2 + C * (o - 2) + C * u
    if s == 1:
        if o == 0:
            return A + C * (u - 1)
        return B + C * (o - 1) + C * u
    return C * (o + u)


def counts(o, h, first):
    kids = [c for c in h["children"] if o.exists(c, first)]
    child = [c for c in kids if o.is_child(c, first) and c.get("in_care", True)]
    if first < J.REFORM:
        u = sum(1 for c in child if o.is_under_3(c["birth_date"], first))
        rest = [c for c in child if not o.is_under_3(c["birth_date"], first)]
        m = sum(1 for c in rest if first <= o.fy_end(c["birth_date"], 12))
        j = sum(1 for c in rest if o.fy_end(c["birth_date"], 12) < first <= o.fy_end(c["birth_date"], 15))
        hs = sum(1 for c in rest if first > o.fy_end(c["birth_date"], 15))
        return pre_art6(u, m, j, hs)
    s = sum(1 for c in kids if o.sibling_counts(c, first))
    u = sum(1 for c in child if o.is_under_3(c["birth_date"], first))
    return post_art6(s, len(child) - u, u)


class TestStatuteCrosscheck(unittest.TestCase):
    def test_per_child_model_equals_article_6(self):
        o = J.ORACLE
        months = [date(y, m, 1) for y in (2023, 2024, 2025, 2026) for m in range(1, 13) if date(y, m, 1) >= date(2022, 10, 1)]
        checked = 0
        for h in J.generate_households(200):
            poor = dict(h, income={k: 0 for k in h["income"]})
            for first in months:
                with self.subTest(h["id"], month=first.isoformat()):
                    self.assertEqual(o.monthly_amount(poor, first), counts(o, poor, first))
                checked += 1
        self.assertGreater(checked, 5000)


if __name__ == "__main__":
    unittest.main()

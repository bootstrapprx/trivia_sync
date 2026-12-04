import unittest
from decimal import Decimal as D
from athena_scoring import (
    QUESTION_WEIGHTS, LESSON_WEIGHTS, classify_question, classify_lesson,
    reviewer_consensus, calibrate, reward_target, advance_target, stars_for,
    difficulty_band,
)


class ScoringTests(unittest.TestCase):
    def test_question_original_examples(self):
        q = classify_question(dict(zip(QUESTION_WEIGHTS, [75,70,55,60,80,50])))
        self.assertEqual(D(q['indice_bruto']), D('67'))
        self.assertEqual(q['nota_dificuldade'], '3.35')
        self.assertEqual(q['faixa'], 'Difícil')
        self.assertEqual(stars_for('68.5'), D('3.43'))

    def test_lesson_original_examples(self):
        for score, stars, budget in [(0,'0.00',20),(20,'1.00',36),
                                     (45,'2.25',56),(80,'4.00',84),(100,'5.00',100)]:
            r = classify_lesson(dict.fromkeys(LESSON_WEIGHTS, score))
            self.assertEqual((r['stars'],r['xp_budget']), (stars,budget))
        r = classify_lesson(dict(zip(LESSON_WEIGHTS,[75,60,50,40,80])))
        self.assertEqual((D(r['index']),r['stars'],r['xp_budget']), (D('62.5'),'3.13',70))

    def test_question_bounds_and_bands(self):
        for score, stars, band in [(0,'0.00','Muito fácil'),(20,'1.00','Fácil'),
                                   (40,'2.00','Média'),(60,'3.00','Difícil'),
                                   (80,'4.00','Muito difícil'),(100,'5.00','Muito difícil')]:
            r = classify_question(dict.fromkeys(QUESTION_WEIGHTS, score))
            self.assertEqual((r['nota_dificuldade'],r['faixa']), (stars,band))
        self.assertEqual(difficulty_band(stars_for('19.9')), 'Fácil')

    def test_invalid_inputs(self):
        for weights, fn in [(QUESTION_WEIGHTS,classify_question),(LESSON_WEIGHTS,classify_lesson)]:
            for bad in [True,-1,101,'NaN','Infinity','not a score',None,[]]:
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    fn(dict.fromkeys(weights,bad))
            with self.assertRaises(ValueError):
                fn({})
            with self.assertRaises(ValueError):
                fn({**dict.fromkeys(weights,10),'extra':10})
            for non_map in [list(weights), tuple(weights), set(weights), None, 123]:
                with self.subTest(non_map=non_map), self.assertRaises(ValueError):
                    fn(non_map)

    def test_review_threshold(self):
        for weights in (QUESTION_WEIGHTS, LESSON_WEIGHTS):
            a = dict.fromkeys(weights,20)
            b = dict.fromkeys(weights,40)
            self.assertFalse(reviewer_consensus([a,b],weights)['needs_review'])
            c = dict.fromkeys(weights,41)
            report = reviewer_consensus([a,b,c],weights)
            self.assertTrue(report['needs_review'])
            self.assertEqual(set(report['flagged']),set(weights))
            self.assertEqual(report['means'][next(iter(weights))],D(101)/3)
            self.assertFalse(reviewer_consensus([a],weights)['multiple_reviewers'])

    def test_calibration(self):
        q = calibrate(67,'0.4',400,kind='question')
        l = calibrate(67,'0.4',400,kind='lesson')
        self.assertEqual((q['weight'],q['suggested_index'],q['stars']), (D('.8'),D('61.4'),D('3.07')))
        self.assertEqual((l['weight'],l['suggested_index']), (D('.4'),D('64.2')))
        for kind in ('question','lesson'):
            r = calibrate(67,None,0,kind=kind)
            self.assertEqual((r['empirical_index'],r['weight'],r['suggested_index']),(None,D(0),D(67)))
        for p,n in [(None,1),('NaN',1),(1.1,1),(.5,-1),(.5,True)]:
            with self.assertRaises(ValueError):
                calibrate(67,p,n,kind='question')

    def test_reward_milestones_and_topups(self):
        self.assertEqual(reward_target(36,'none'),0)
        self.assertEqual(reward_target(36,'practice'),10)
        maximum, awarded = 0, 0
        for target, expected in [(10,10),(36,26),(56,20),(84,28),(84,0),(36,0)]:
            maximum, delta = advance_target(maximum,target,awarded)
            self.assertEqual(delta,expected)
            awarded += delta
        self.assertEqual((maximum,awarded),(84,84))
        self.assertEqual(advance_target(0,84,0),(84,84))
        self.assertEqual(advance_target(84,36,84),(84,0))
        with self.assertRaises(ValueError):
            reward_target(True,'mastery')
        with self.assertRaises(ValueError):
            advance_target(0,-1,0)


if __name__ == '__main__':
    unittest.main()

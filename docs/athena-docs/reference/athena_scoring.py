"""Candidate arithmetic contracts; no Frappe, authorization or persistence."""
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

QUESTION_WEIGHTS = dict(cognitive=25, content=20, textual=15, operations=15,
                        distractors=15, exceptions=10)
LESSON_WEIGHTS = dict(cognitive=30, integration=20, autonomy=20,
                      operations=15, transfer=15)
QUESTION_POLICY = 'question-stars-2.0-draft'
LESSON_POLICY = 'lesson-stars-xp-0.2-draft'
D = Decimal


def number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError('Invalid numeric input')
    try:
        result = D(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError('Invalid numeric input') from exc
    if not result.is_finite() or not D(low) <= result <= D(high):
        raise ValueError('Value outside permitted range')
    return result


def round_half_up(value, places=2):
    return value.quantize(D(1).scaleb(-places), rounding=ROUND_HALF_UP)


def validated(scores, weights):
    if not isinstance(scores, Mapping) or set(scores) != set(weights):
        raise ValueError('Provide a mapping of exactly the required dimensions')
    return {k: number(scores[k], 0, 100) for k in weights}


def index_for(scores, weights):
    scores = validated(scores, weights)
    return sum((scores[k] * w for k, w in weights.items()), D(0)) / 100


def stars_for(index):
    return round_half_up(number(index, 0, 100) / 20)


def difficulty_band(stars):
    stars = number(stars, 0, 5)
    for limit, name in [(1, 'Muito fácil'), (2, 'Fácil'), (3, 'Média'),
                        (4, 'Difícil')]:
        if stars < limit:
            return name
    return 'Muito difícil'


def xp_budget(stars):
    return int(round_half_up(D(20) + 16 * number(stars, 0, 5), 0))


def classify_question(scores, question_id=''):
    index = index_for(scores, QUESTION_WEIGHTS)
    stars = stars_for(index)
    return {'id': question_id, 'indice_bruto': str(index),
            'nota_dificuldade': str(stars), 'faixa': difficulty_band(stars),
            'metodo': 'avaliação ponderada', 'versao_pesos': '1.1',
            'versao_politica': QUESTION_POLICY}


def classify_lesson(scores):
    index = index_for(scores, LESSON_WEIGHTS)
    stars = stars_for(index)
    return {'version': LESSON_POLICY, 'index': str(index), 'stars': str(stars),
            'band': difficulty_band(stars), 'xp_budget': xp_budget(stars)}


def reviewer_consensus(evaluations, weights, threshold=20):
    """Report means and review gate; a flagged mean is NOT approved."""
    rows = [validated(row, weights) for row in evaluations]
    if not rows:
        raise ValueError('At least one evaluation is required')
    threshold = number(threshold, 0, 100)
    means = {k: sum((row[k] for row in rows), D(0)) / len(rows) for k in weights}
    spread = {k: max(row[k] for row in rows) - min(row[k] for row in rows)
              for k in weights}
    flagged = [k for k, delta in spread.items() if delta > threshold]
    return {'means': means, 'spread': spread, 'flagged': flagged,
            'needs_review': bool(flagged), 'multiple_reviewers': len(rows) > 1}


def calibrate(index, p, n, *, kind):
    """Return an editorial suggestion, never update a published rating."""
    index = number(index, 0, 100)
    if type(n) is not int or n < 0:
        raise ValueError('n must be a nonnegative integer')
    if kind not in ('question', 'lesson'):
        raise ValueError('Unknown calibration policy')
    cap = D(1) if kind == 'question' else D('0.5')
    if n == 0:
        if p is not None:
            number(p, 0, 1)
        empirical, confidence, suggested = None, D(0), index
    else:
        p = number(p, 0, 1)
        empirical = 100 * (1 - p)
        confidence = cap * D(n) / (n + 100)
        suggested = (1 - confidence) * index + confidence * empirical
    stars = stars_for(suggested)
    return {'editorial_index': index, 'empirical_index': empirical,
            'weight': confidence, 'suggested_index': suggested,
            'stars': stars, 'band': difficulty_band(stars)}


def reward_target(budget, milestone):
    if type(budget) is not int or not 20 <= budget <= 100:
        raise ValueError('Invalid approved XP budget')
    ratios = {'none': D(0), 'practice': D('0.30'), 'mastery': D(1)}
    if milestone not in ratios:
        raise ValueError('Invalid milestone')
    return int(D(budget) * ratios[milestone])


def advance_target(previous_max, validated_target, already_awarded):
    """Pure arithmetic. The caller must validate evidence and transact atomically."""
    if any(type(v) is not int or v < 0 for v in
           (previous_max, validated_target, already_awarded)):
        raise ValueError('XP targets must be nonnegative integers')
    if previous_max > 100 or validated_target > 100:
        raise ValueError('Target exceeds candidate policy maximum')
    new_max = max(previous_max, validated_target)
    return new_max, max(0, new_max - already_awarded)

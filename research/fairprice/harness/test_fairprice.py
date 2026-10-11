"""Tests for the fair-price fixes of the code review (items 1.6, 1.7, 1.8, 1.9, 2.3, 2.11 FP-9, 3.2, 4.3).

    .venv/bin/python research/fairprice/harness/test_fairprice.py        (unittest; ~1 min on research.db)

Reads central/research.db read-only through the harness caches (rebuilt when their stamp differs); writes only
into a temporary folder. Nothing here prints a seller name.
"""
import copy
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
FP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, FP)
import data  # noqa: E402
import evaluate as E  # noqa: E402
import folds as FO  # noqa: E402
import mm_paths  # noqa: E402
import fair_v3  # noqa: E402
from fair_v3 import FairModel, GROUPS  # noqa: E402

_C = {}


def ev():
    if 'ev' not in _C:
        _C['ev'] = data.load_events()
    return _C['ev']


def iev():
    if 'iev' not in _C:
        _C['iev'] = fair_v3.item_events(ev())
    return _C['iev']


def fitted():
    """fair_v3 fitted as the harness does (bucketed events), and the same on item events."""
    if 'm' not in _C:
        e = ev()
        m = FairModel().fit(e.truncate(data.T_CUTOFF), data.T_CUTOFF)
        m.prepare(e)
        mi = FairModel().fit(iev().truncate(data.T_CUTOFF), data.T_CUTOFF)
        mi.prepare(iev())
        _C['m'], _C['mi'] = m, mi
    return _C['m'], _C['mi']


class Duplicates(unittest.TestCase):         # review 1.7
    def test_events_drop_the_content_duplicates(self):
        dup = mm_paths.duplicate_sales(mm_paths.DB, expect=data.N_DOUBLE_COUNT)
        ids = set(ev().sales.sale_id)
        self.assertFalse(ids & set(dup), 'a double-counted sale is in the events')
        if os.path.basename(mm_paths.DB) == 'research.db' and dup == [26087, 26088]:
            # the 2026-10-10 snapshot: 46676/46677 are genuine first-sight equipment sales now
            self.assertTrue({46676, 46677} <= ids)

    def test_cache_is_stamped(self):
        ev()                      # (builds the cache in a fresh MM_WORK: the test must not depend on run order)
        self.assertTrue(mm_paths.check_stamp(data.CACHE, data.fingerprint(data.events_what())))

    def test_quote_events_must_be_stamped(self):
        """events.pkl is built only from a quote_events.pkl stamped for this snapshot, and its stamp records which
        quote_events.pkl it came from (a later quote_book rebuild makes it stale)."""
        d = tempfile.mkdtemp()
        saved = data.QUOTE_EVENTS
        try:
            data.QUOTE_EVENTS = os.path.join(d, 'quote_events.pkl')
            with self.assertRaises(AssertionError):            # missing
                data.check_quote_events()
            pd.to_pickle(pd.DataFrame({'t': [1.0]}), data.QUOTE_EVENTS)
            with self.assertRaisesRegex(AssertionError, 'not stamped'):
                data.check_quote_events()
            other = dict(mm_paths.fingerprint(mm_paths.DB), listings_price_sum=-1.0)
            mm_paths.stamp_pickle(data.QUOTE_EVENTS, other)      # stamped for other content (a stale table)
            with self.assertRaisesRegex(AssertionError, 'listings_price_sum'):
                data.check_quote_events()
            mm_paths.stamp_pickle(data.QUOTE_EVENTS, mm_paths.fingerprint(mm_paths.DB))
            data.check_quote_events()                          # this snapshot's stamp: accepted
            w0 = data.events_what()
            os.utime(data.QUOTE_EVENTS, ns=(1, 1))                # quote_events.pkl rewritten
            self.assertNotEqual(data.events_what(), w0)
        finally:
            data.QUOTE_EVENTS = saved
            shutil.rmtree(d)


class Stamps(unittest.TestCase):              # review 2.3
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_cached_rebuilds_when_stale(self):
        p = os.path.join(self.d, 'x.pkl')
        calls = []

        def build():
            calls.append(1)
            return pd.DataFrame({'a': [len(calls)]})
        self.assertEqual(data.cached(p, 'v1', build).a[0], 1)
        self.assertEqual(data.cached(p, 'v1', build).a[0], 1)          # stamp matches: loaded
        self.assertEqual(len(calls), 1)
        self.assertEqual(data.cached(p, 'v2', build).a[0], 2)          # another version: rebuilt
        pd.to_pickle(pd.DataFrame({'a': [99]}), p)                     # rewritten behind the stamp
        self.assertEqual(data.cached(p, 'v2', build).a[0], 3)
        os.remove(p + '.stamp.json')                                   # unstamped (every cache before 2.3)
        self.assertEqual(data.cached(p, 'v2', build).a[0], 4)
        self.assertEqual(data.cached(p, 'v2', build, rebuild=True).a[0], 5)

    def test_queries_cache_knows_its_events(self):
        e = ev()
        d = tempfile.mkdtemp(dir=self.d)
        saved = E.QCACHE
        E.QCACHE = os.path.join(d, 'q.pkl')
        try:
            Qb = E.build_queries(e)
            self.assertTrue(Qb['flat'].key.str.contains('|', regex=False).any())
            Qi = E.build_queries(iev())                              # same path, item events: rebuilt
            self.assertFalse(Qi['flat'].key.str.contains('|', regex=False).any())
            self.assertTrue(mm_paths.check_stamp(E.QCACHE, data.fingerprint(f'{E.QVERSION} / {E._events_id(iev())}')))
        finally:
            E.QCACHE = saved

    def test_window_asserts(self):
        e = ev()
        Q = E.build_queries(e)
        E.check_window(e, Q)                                            # the real thing passes
        late = e.sales.copy()
        late.loc[late.index[-1], 't_known'] = data.T_END + 0.01
        with self.assertRaises(AssertionError):
            data.check_window(late, e.quotes)
        with self.assertRaises(AssertionError):                         # a cache from an older snapshot
            data.check_window(e.sales[e.sales.t_known < data.T_END - 0.1], e.quotes[e.quotes.t < data.T_END - 0.1])
        Q2 = dict(Q, sales=Q['sales'].assign(t=Q['sales'].t - 0.1))
        with self.assertRaises(AssertionError):
            E.check_window(e, Q2)


class Baselines(unittest.TestCase):           # review 1.8
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.out = E.OUT
        E.OUT = self.d

    def tearDown(self):
        E.OUT = self.out
        shutil.rmtree(self.d)

    def _run(self, name, S, t_end=None):
        os.makedirs(os.path.join(self.d, name))
        rows = [('meta', 'all', 'name', name)]
        if t_end is not None:
            rows += [('meta', 'all', 'T_START', repr(t_end - 0.5)), ('meta', 'all', 'T_END', repr(t_end))]
        pd.DataFrame(rows, columns=['section', 'group', 'metric', 'value']).to_csv(
            os.path.join(self.d, name, 'summary.csv'), index=False)
        S.to_pickle(os.path.join(self.d, name, 'sale_errors.pkl'))

    def test_pairing_needs_same_window_and_sales(self):
        S = pd.DataFrame({'sale_id': [1, 2, 3], 'key': 'a', 'e': [0.1, 0.2, 0.3]})
        self._run('ok', S, data.T_END)
        self._run('old', S)                                         # no window recorded (before 1.8)
        self._run('other', S, data.T_END - 0.2)                     # another window
        self._run('fewer', S.iloc[:2], data.T_END)                  # not the same sales
        self.assertIsNone(E._not_comparable('ok', S))
        self.assertIn('no window', E._not_comparable('old', S))
        self.assertIn('window', E._not_comparable('other', S))
        self.assertIn('differ', E._not_comparable('fewer', S))
        C = E.compare()
        self.assertEqual(sorted(C.forecaster), ['fewer', 'ok'])     # 'old' and 'other' left out

    def test_rescore_checks_both_window_ends(self):
        self.assertTrue(E.same_window((data.T_START, data.T_END)))
        self.assertFalse(E.same_window((data.T_START - 0.25, data.T_END)))   # same end, longer window
        self.assertFalse(E.same_window((data.T_START, data.T_END - 0.1)))
        self.assertFalse(E.same_window(None))
        S = pd.DataFrame({'sale_id': [1], 'key': 'a', 'e': [0.1]})
        self._run('longer', S, data.T_END)
        f = os.path.join(self.d, 'longer', 'summary.csv')
        R = pd.read_csv(f)
        R.loc[R.metric == 'T_START', 'value'] = repr(data.T_START - 0.25)
        R.to_csv(f, index=False)
        with self.assertRaisesRegex(AssertionError, 'another window'):
            E.rescore('longer')


class FairV3(unittest.TestCase):
    def test_bucketed_events_predict_by_item(self):              # review 1.9
        m, mi = fitted()
        self.assertAlmostEqual(m.k, mi.k, places=12)
        self.assertEqual(m.s0, mi.s0)
        Q = E.build_queries(ev())
        eq = Q['sales'][Q['sales'].segment == 'Equip']
        self.assertGreater(len(eq), 1000)
        n_nan = 0
        for k, g in eq.groupby('key'):
            a, b = m.predict(k, g.t.values)
            n_nan += int((~np.isfinite(a) | ~np.isfinite(b)).sum())
            a2, b2 = mi.predict(k.split('|')[0], g.t.values)
            np.testing.assert_array_equal(a, a2)
            np.testing.assert_array_equal(b, b2)
        self.assertEqual(n_nan, 0)
        self.assertEqual(fair_v3.item_events(ev().truncate(data.T_CUTOFF)).t_known_max, data.T_CUTOFF)

    def test_fit_uses_only_data_before_cutoff(self):              # review 1.6
        m, mi = fitted()
        self.assertEqual(mi.fit_info['t_cutoff'], data.T_CUTOFF)
        self.assertLess(mi.fit_info['t_data_max'], data.T_CUTOFF)
        g = FairModel().fit(iev(), data.T_CUTOFF)                  # full events: truncated inside fit
        self.assertEqual((g.k, g.s0, g.p0, g.zq), (mi.k, mi.s0, mi.p0, mi.zq))
        t0 = data.T_END - 1.0
        h = FairModel.from_db(t_fit=t0)
        self.assertEqual(h.fit_info['t_cutoff'], t0)
        self.assertLess(h.fit_info['t_data_max'], t0)

    def test_refit_copy_catches_late_constants(self):            # review 1.6: check_fair / audit refit
        m, mi = fitted()
        q = iev().sales
        k = q.key.value_counts().index[0]
        t = float(q[q.key == k].t_known.max()) - data.ONE_SECOND     # late in the window
        r = mi.refit_copy(iev().truncate(t))
        a, b = mi.predict(k, np.array([t]))
        a2, b2 = r.predict(k, np.array([t]))
        self.assertEqual((a[0], b[0]), (a2[0], b2[0]))
        self.assertEqual(r.k, mi.k)
        early = data.T_CUTOFF - 0.25                                # a query before the cutoff
        r2 = mi.refit_copy(iev().truncate(early))                  # constants then come from less data
        self.assertNotEqual(r2.k, mi.k)
        self.assertEqual(mi.fit_info['t_cutoff'], data.T_CUTOFF)    # refit did not touch the original

    def test_audit_refit_fails_a_leaky_fit(self):                 # review 1.6: the harness audit has teeth
        class Leaky(FairModel):                                    # fair_v3's fit before the fix, given more data
            name = 'leaky'

            def fit(self, events, t_cutoff):
                FairModel.fit(self, events, events.t_known_max or data.T_END)
                self.fit_info['t_cutoff'] = t_cutoff
                return self
        e = ev()                                                   # bucketed: the harness's own path
        Q = E.build_queries(e)
        for cls, bad in ((FairModel, False), (Leaky, True)):
            f = cls().fit(e.truncate(data.T_CUTOFF), data.T_CUTOFF)
            f.prepare(e)
            sub = Q['sales'].drop_duplicates('key').head(40)
            P, _ = E.run_forecaster(f, e, sub[['key', 't']].sort_values(['key', 't']), verbose=False)
            a = E.causality_audit(f, e, {'sales': sub, 'grid': sub.iloc[:0][['key', 't']]}, P, n=12, n_refit=3)
            self.assertEqual(a['n_refit'], 3)
            self.assertEqual(a['n_fail'] - a['n_refit_fail'], 0)        # the plain truncation test passes both
            self.assertEqual(a['n_refit_fail'] > 0, bad, cls.name)
        late = FairModel().fit(e.truncate(data.T_END), data.T_END)
        late.prepare(e)
        with self.assertRaises(AssertionError):                        # constants fitted after a query time
            E.causality_audit(late, e, {'sales': sub, 'grid': sub.iloc[:0][['key', 't']]}, P, n=5)

    def test_refit_resets_zq(self):                               # review 2.11 FP-9
        m = FairModel().fit(iev().truncate(data.T_CUTOFF), data.T_CUTOFF)
        self.assertIsNotNone(m.zq)
        tiny = iev().truncate(iev().sales.t_known.min() + 0.02)      # too few calibration sales (<= 100)
        m.fit(tiny, tiny.t_known_max)
        self.assertIsNone(m.zq)
        self.assertEqual(m.k, 1.0)

    def test_parameter_validation(self):                          # review 2.11 FP-9
        for bad in (dict(phi=1.0), dict(phi=0.0), dict(phi={'default': 0.9, 'Etc': 1.0}),
                    dict(alpha={'Etc': 0.1}), dict(alpha={'default': 0.1, 'Nope': 0.2}), dict(s0_ref='x')):
            with self.assertRaises(ValueError, msg=str(bad)):
                FairModel(**bad)
        m = FairModel(alpha={'default': 0.08, 'Cash/NX': 0.1})
        self.assertEqual([m.par('alpha', g) for g in GROUPS], [0.1, 0.08, 0.08, 0.08, 0.08])
        FairModel(alpha={g: 0.08 for g in GROUPS})

    def test_s0_does_not_grow_with_the_trend(self):               # review 3.2
        rng = np.random.default_rng(0)
        rows = []
        for j in range(30):                                        # 30 items, 200 sales over 4 days, sd 0.1
            t = np.sort(rng.uniform(0, 4, 200))
            for slope in (0.0, 0.2):                               # flat vs +0.2 log10 per day
                rows.append(pd.DataFrame({'key': f'{j}_{slope}', 't_known': t, 'segment': 'Etc' if slope else 'Use',
                                          'lp': 3 + slope * t + rng.normal(0, 0.1, len(t))}))
        s = pd.concat(rows).sort_values('t_known')
        med, loc = fair_v3._fit_s0(s, 'median'), fair_v3._fit_s0(s, 'prev20')
        self.assertGreater(med['Etc'] ** .5, 0.2)                  # all-history median: the trend inflates it
        self.assertLess(abs(loc['Etc'] ** .5 - loc['Use'] ** .5), 0.02)
        self.assertLess(abs(loc['Use'] ** .5 - 0.105), 0.015)      # ~ the true 0.1 (+ the median's own noise)


class Folds(unittest.TestCase):               # review 4.3
    def test_validate_scripts_share_folds(self):
        saved = (E.QCACHE, E.QVERSION, E.OUT)                     # work_v3/common.py repoints these at import
        try:
            import validate                                        # noqa: F401 (fairprice/validate.py)
            sys.path.insert(0, os.path.join(FP, 'work_v3'))
            import validate_v3
        finally:
            E.QCACHE, E.QVERSION, E.OUT = saved
        self.assertIs(validate.FOLDS, FO.FOLDS)
        self.assertIs(validate_v3.FOLDS, FO.FOLDS)
        self.assertIs(validate.paired, FO.paired)
        self.assertIs(validate_v3.probe, FO.probe)
        self.assertEqual(FO.FOLDS['B'], (data.T_CUTOFF - 0.5, data.T_CUTOFF))

    def test_probe_keeps_t_known_max(self):
        e = iev().truncate(FO.FOLDS['B'][1])
        m = FairModel().fit(e.truncate(FO.FOLDS['B'][0]), FO.FOLDS['B'][0])
        seen = []

        class Spy(FairModel):
            def prepare(self, events):
                seen.append(events.t_known_max)
                return FairModel.prepare(self, events)
        s = copy.copy(m)
        s.__class__ = Spy
        keys = FO.fold_queries(e, *FO.FOLDS['B'])[3][:2]
        FO.probe(s, e, keys, FO.FOLDS['B'][0] + 4 / 24, 'step')
        self.assertEqual(seen, [e.t_known_max, e.t_known_max])


if __name__ == '__main__':
    unittest.main(verbosity=2)

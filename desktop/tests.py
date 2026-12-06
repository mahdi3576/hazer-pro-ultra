import unittest
import queue
from datetime import datetime
import hazer_bot as h

class CoreTests(unittest.TestCase):
    def test_persian_normalization(self):
        self.assertEqual(h.norm('ي ك آ حاضر‌ هستم'), 'یکاحاضرهستم')

    def test_include_exclude(self):
        self.assertTrue(h.decide('من حاضر هستم', ['حاضر'], ['غایب']))
        self.assertFalse(h.decide('غایب هستم', ['حاضر', 'غایب'], ['غایب']))
        self.assertFalse(h.decide('حاضر نیستم', ['حاضر'], ['نیستم']))

    def test_split_words(self):
        self.assertEqual(h.split_words('حاضر، غایب;غیبت\nتاخیر'), ['حاضر', 'غایب', 'غیبت', 'تاخیر'])

    def test_schedule_cleaning(self):
        result = h.clean_sched({'on': True, 'week': [[{'chat':'ریاضی','from':'08:00','to':'09:00'}, {'chat':'bad','from':'x','to':'y'}]]})
        self.assertTrue(result['on'])
        self.assertEqual(len(result['week'][0]), 1)

    def test_manual_mode_queues_keyword_match_for_confirmation(self):
        worker = h.Worker(None)
        worker.ui_q = queue.Queue()
        worker.approvals_enabled = True
        worker.include, worker.exclude = ['حاضر'], ['غایب']
        class FakePage:
            def evaluate(self, *_args, **_kwargs):
                return [
                    {'sig':'poll-1', 'i':0, 'text':'حاضر هستم', 'chosen':False, 'context':'حضور'},
                    {'sig':'poll-1', 'i':1, 'text':'غایب هستم', 'chosen':False, 'context':'حضور'},
                ]
        worker.page = FakePage()
        worker.check_polls('گروه آزمایشی')
        self.assertEqual(len(worker.pending), 1)
        self.assertEqual(next(iter(worker.pending.values()))['text'], 'حاضر هستم')
        self.assertEqual(worker.voted, set())

    def test_auto_mode_clicks_first_keyword_match_without_ai(self):
        worker = h.Worker(None)
        worker.ui_q = queue.Queue()
        worker.approvals_enabled = False
        worker.include, worker.exclude = ['حاضر'], ['غایب']
        rows = [
            {'sig':'poll-2', 'i':0, 'text':'حاضر هستم', 'chosen':False, 'context':'حضور'},
            {'sig':'poll-2', 'i':1, 'text':'غایب هستم', 'chosen':False, 'context':'حضور'},
        ]
        class FakeLocator:
            def __init__(self): self.clicked = False
            def nth(self, index): self.index = index; return self
            def count(self): return 2
            def inner_text(self): return rows[self.index]['text']
            def click(self, **_kwargs): self.clicked = True
        class FakePage:
            def __init__(self): self.loc = FakeLocator()
            def evaluate(self, *_args, **_kwargs): return rows
            def locator(self, _selector): return self.loc
        page = FakePage(); worker.page = page
        worker.check_polls('گروه آزمایشی')
        self.assertTrue(page.loc.clicked)
        self.assertIn('گروه آزمایشی||poll-2', worker.voted)
        self.assertEqual(worker.pending, {})

    def test_auto_mode_does_not_choose_excluded_or_unmatched_poll(self):
        worker = h.Worker(None)
        worker.ui_q = queue.Queue()
        worker.approvals_enabled = False
        worker.include, worker.exclude = ['حاضر'], ['غایب']
        class FakePage:
            def evaluate(self, *_args, **_kwargs):
                return [{'sig':'poll-3', 'i':0, 'text':'غایب هستم', 'chosen':False, 'context':'حضور'}]
        worker.page = FakePage()
        worker.check_polls('گروه آزمایشی')
        self.assertEqual(worker.voted, set())
        self.assertEqual(worker.pending, {})

    def test_dashboard_contains_clock_and_premium_widgets(self):
        self.assertIn('id="big-clock"', h.PAGE)
        self.assertIn('id="jalali-date"', h.PAGE)
        self.assertIn('id="gregorian-date"', h.PAGE)
        self.assertIn('id="timeline"', h.PAGE)
        self.assertIn('id="command-overlay"', h.PAGE)
        self.assertIn('id="export-logs"', h.PAGE)

    def test_plan_now_manual(self):
        plan = h.empty_plan(); plan['selected']=['گروه الف']
        info, chats = h.plan_now(plan, datetime(2026, 12, 1, 10, 0))
        self.assertEqual(info['kind'], 'manual')
        self.assertEqual(chats, ['گروه الف'])


    def test_group_specific_rules_override_global_rules(self):
        worker = h.Worker(None)
        worker.ui_q = queue.Queue()
        worker.approvals_enabled = True
        worker.include, worker.exclude = ['حاضر'], ['غایب']
        worker.group_rules = {'گروه آزمایشی': {'include': 'ثبت شد', 'exclude': 'لغو'}}
        class FakePage:
            def evaluate(self, *_args, **_kwargs):
                return [
                    {'sig':'poll-rules', 'i':0, 'text':'حاضر هستم', 'chosen':False, 'context':'وضعیت'},
                    {'sig':'poll-rules', 'i':1, 'text':'ثبت شد', 'chosen':False, 'context':'وضعیت'},
                ]
        worker.page = FakePage()
        worker.check_polls('گروه آزمایشی')
        self.assertEqual(next(iter(worker.pending.values()))['text'], 'ثبت شد')

    def test_group_specific_exclusion_has_priority(self):
        worker = h.Worker(None)
        worker.ui_q = queue.Queue()
        worker.approvals_enabled = True
        worker.include, worker.exclude = ['حاضر'], []
        worker.group_rules = {'گروه آزمایشی': {'include': 'حاضر', 'exclude': 'حاضر'}}
        class FakePage:
            def evaluate(self, *_args, **_kwargs):
                return [{'sig':'poll-rules-2', 'i':0, 'text':'حاضر هستم', 'chosen':False, 'context':'وضعیت'}]
        worker.page = FakePage()
        worker.check_polls('گروه آزمایشی')
        self.assertEqual(worker.pending, {})
        self.assertEqual(worker.voted, set())


    def test_persian_only_interface_and_ten_themes_present(self):
        self.assertIn('<html lang="fa" dir="rtl">', h.PAGE)
        self.assertNotIn('language-toggle', h.PAGE)
        self.assertNotIn('function setLanguage(', h.PAGE)
        self.assertNotIn('lang-en', h.PAGE)
        self.assertNotIn('dir="ltr"', h.PAGE)
        for theme in ('midnight_luxury','emerald_finance','purple_nebula','arctic_minimal','sunset_fusion','obsidian_red','ocean_breeze','aurora','graphite','platinum'):
            self.assertIn(f'id:\'{theme}\'', h.PAGE)

    def test_v60_studios_backup_and_live_monitor_present(self):
        for marker in ('theme-studio','automation-studio','live-monitor','backup-export','backup-import','/api/backup','/api/restore','apply-custom-theme'):
            self.assertIn(marker, h.PAGE if marker not in ('/api/backup','/api/restore') else h.Handler.do_GET.__code__.co_consts.__str__() + h.Handler.route.__code__.co_consts.__str__())

    def test_accessible_reduced_motion_and_ambient_background(self):
        self.assertIn('ambientDrift', h.PAGE)
        self.assertIn('prefers-reduced-motion:reduce', h.PAGE)

if __name__ == '__main__':
    unittest.main()


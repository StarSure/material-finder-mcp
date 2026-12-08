import unittest
from unittest.mock import patch

import server


class SearchScenarios(unittest.TestCase):
    def test_colloquial_queries_keep_conditions(self):
        cases = [
            ('有没有三年级语文的阅读理解呀', (3, '语文', None, None, False), ['阅读理解']),
            ('帮我找一份五上数学期末试卷，带答案', (5, '数学', '上册', None, True), ['期末', '卷']),
            ('二年级数学计算题不要答案', (2, '数学', None, None, False), ['计算题']),
            ('四年级上册数学试题', (4, '数学', '上册', None, False), ['卷']),
        ]
        for query, conditions, terms in cases:
            with self.subTest(query=query):
                parsed = server.parse_name(query)
                self.assertEqual(parsed[:5], conditions)
                self.assertEqual(server.name_terms(parsed[5]), terms)

    def test_broad_requests_ask_for_a_type(self):
        with patch.object(server, 'search_online') as online:
            self.assertEqual(server.search_materials(name='三年级语文资料').status, 'query_required')
            online.assert_not_called()

    def test_negative_and_conflicting_answer_requirements(self):
        with patch.object(server, 'CATALOG_PATH', None), patch.object(server, 'search_online', return_value=[]) as online:
            server.search_materials(name='二年级口算不要答案')
            self.assertTrue(online.call_args.args[-1])
            online.reset_mock()
            result = server.search_materials(name='二年级口算不要答案', needs_answers=True)
            self.assertEqual(result.status, 'query_required')
            online.assert_not_called()

    def test_online_does_not_return_explicit_wrong_answer_state(self):
        data = {'items': [
            {'title': '二年级数学口算无答案', 'tags': ['grade-2', 'math-p'], 'url': 'https://pan.quark.cn/s/abc'},
            {'title': '二年级数学口算含答案', 'tags': ['grade-2', 'math-p'], 'url': 'https://pan.quark.cn/s/def'},
            {'title': '二年级数学口算练习', 'tags': ['grade-2', 'math-p'], 'url': 'https://pan.quark.cn/s/ghi'},
        ]}
        with patch.object(server, 'read_json', return_value=data), patch.object(server, 'check_share', return_value='可打开'):
            with_answers = server.search_online(['口算'], 2, '数学', None, None, True, 5)
            self.assertEqual({h.has_answers for h in with_answers}, {True, None})
            without_answers = server.search_online(['口算'], 2, '数学', None, None, False, 5, True)
            self.assertEqual(len(without_answers), 1)
            self.assertIs(without_answers[0].has_answers, False)


if __name__ == '__main__':
    unittest.main()

"""Exercise role scope without building or editing a presentation."""
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from font_trials import check_font_policy, check_svg, resolve_font_mode, validate_trials


class FontScope(unittest.TestCase):
    def setUp(self):
        self.policy = {'mode': 'research', 'basis': 'Department rules for the defence',
                       'families': {'title': 'Source Han Serif', 'body': 'Arial'}}
        self.title = {'mode': 'specified', 'family': 'Source Han Serif', 'basis': 'Department heading',
                      'sample': '文物研究', 'effect': 'Readable heading', 'decision': 'Keep the master'}
        self.body = dict(self.title, family='Arial', basis='Shared body typeface', sample='12 mm')
        self.cover = {'id': 'cover', 'font_review': {'title': {}}, 'requirements': [],
                      'reference_use': {'mode': 'direct', 'pages': ['r1']}}
        self.inside = {'id': 'data', 'font_review': {'body': {}}, 'requirements': []}
        self.plan = {'brief': {'input_mode': 'detailed_brief', 'font_policy': self.policy},
                     'slides': [self.cover, self.inside], 'requirements': [],
                     'font_trials': {'title': self.title, 'body': self.body}}

    def permit_cover(self):
        self.policy['families'].pop('title')
        self.policy['open_roles'] = {'title': 'cover-only'}
        self.cover['requirements'].append('cover-only')
        self.plan['requirements'].append({'id': 'cover-only', 'scope': 'pages', 'origin': 'user',
                                          'text': 'Only reselect the cover title font', 'font_roles': ['title']})
        self.title['mode'] = 'compared'

    def route(self, domain, use, text=None):
        self.policy.pop('mode', None)
        self.policy.update(domain=domain, template_use=use, basis=text or 'Use the task and reading context')
        if text:
            self.plan['requirements'].append({'id': 'layout', 'origin': 'user', 'scope': 'deck', 'text': text})
            self.policy['template_requirement'] = 'layout'

    def test_humanities_defence_using_reference_pptx_keeps_an_open_title(self):
        self.route('humanities', 'reference')
        self.plan['brief']['title'] = '考古学论文答辩'
        self.plan['reference_selection'] = {'user_references': ['r1'], 'pages': {'r1': '学校模板.pptx p.2'}}
        self.plan['content_intake'] = {'basis': {'kind': 'research'}}
        self.policy['families'].pop('title')
        self.title['mode'] = 'compared'
        self.assertEqual(resolve_font_mode(self.plan), 'creative')
        check_font_policy(self.plan)
        with self.assertRaisesRegex(ValueError, 'reference-led open choice'):
            validate_trials(self.plan, screening='blind')
        self.policy['mode'] = 'template'
        with self.assertRaisesRegex(ValueError, 'cannot lock'):
            check_font_policy(self.plan)

    def test_stem_with_flexible_layout_keeps_research_type(self):
        self.route('stem', 'reference')
        self.assertEqual(resolve_font_mode(self.plan), 'research')
        validate_trials(self.plan, screening='native')
        self.title['mode'] = 'compared'
        with self.assertRaisesRegex(ValueError, 'preserve title'):
            check_font_policy(self.plan)

    def test_non_stem_research_needs_explicit_deck_instruction(self):
        self.route('humanities', 'none')
        self.policy['mode'] = 'research'
        with self.assertRaisesRegex(ValueError, 'mode_requirement'):
            check_font_policy(self.plan)
        self.policy['mode_requirement'] = 'style'
        req = {'id': 'style', 'origin': 'proposed', 'scope': 'deck', 'text': '这份文学答辩请按理工科研汇报风格做'}
        self.plan['requirements'].append(req)
        with self.assertRaisesRegex(ValueError, 'actual user instruction'):
            check_font_policy(self.plan)
        req.update(origin='user', scope='pages')
        with self.assertRaisesRegex(ValueError, 'page instruction'):
            check_font_policy(self.plan)
        req['scope'] = 'deck'
        self.assertEqual(resolve_font_mode(self.plan), 'research')
        validate_trials(self.plan, screening='native')

    def test_global_template_is_independent_of_discipline_and_needs_authority(self):
        self.route('humanities', 'fixed')
        with self.assertRaisesRegex(ValueError, 'template_requirement'):
            check_font_policy(self.plan)
        self.route('humanities', 'fixed', '必须在院系模板上填，只换文字和图片')
        req = self.plan['requirements'][0]
        for domain in ('humanities', 'stem', 'arts', 'general'):
            self.policy['domain'] = domain
            self.assertEqual(resolve_font_mode(self.plan), 'template')
            validate_trials(self.plan, screening='blind')
        req['scope'] = 'pages'
        with self.assertRaisesRegex(ValueError, 'page instruction'):
            check_font_policy(self.plan)
        req['scope'] = 'deck'
        self.policy['mode'] = 'creative'
        with self.assertRaisesRegex(ValueError, 'fixed template'):
            check_font_policy(self.plan)
        self.policy.pop('mode')
        self.title['mode'] = 'compared'
        with self.assertRaisesRegex(ValueError, 'preserve title'):
            check_font_policy(self.plan)
        self.permit_cover()
        check_font_policy(self.plan)
        self.inside['font_review']['title'] = {}
        with self.assertRaisesRegex(ValueError, 'outside the permitted pages'):
            check_font_policy(self.plan)

    def test_fixed_body_does_not_lock_other_humanities_roles(self):
        self.route('humanities', 'partial', '正文保留学校字体，标题可以重新排')
        self.policy['families'].pop('title')
        self.title['mode'] = 'compared'
        self.assertEqual(resolve_font_mode(self.plan), 'creative')
        check_font_policy(self.plan)
        self.body['family'] = 'Another'
        with self.assertRaisesRegex(ValueError, 'prescribed family'):
            check_font_policy(self.plan)
        self.body['family'] = 'Arial'
        self.plan['requirements'][0]['scope'] = 'pages'
        with self.assertRaisesRegex(ValueError, 'page instruction'):
            check_font_policy(self.plan)
        self.inside['requirements'].append('layout')
        check_font_policy(self.plan)

    def test_declared_routes_cannot_fall_back_to_legacy_on_missing_field(self):
        for policy in ({'domain': 'humanities'}, {'template_use': 'reference'}, {'domain': 'arts', 'template_use': 'typo'}):
            self.plan['brief']['font_policy'] = dict(policy, basis='Unaudited')
            with self.assertRaisesRegex(ValueError, 'domain|template_use'):
                check_font_policy(self.plan)

    def test_outline_has_separate_template_and_discipline_decisions(self):
        from plan_project import documents
        example = Path(__file__).resolve().parents[1] / 'references' / 'plan.example.json'
        plan = json.loads(example.read_text('utf-8-sig'))
        plan['brief']['font_policy'] = {'domain': 'humanities', 'template_use': 'reference',
                                        'basis': '历史学答辩，按内容重排'}
        outline = documents(plan)[0]
        self.assertIn('人文社科', outline)
        self.assertIn('参考模板，可按内容调整', outline)
        self.assertNotIn('科研汇报', outline)
        plan['requirements'].append({'id': 'school', 'origin': 'user', 'scope': 'deck', 'text': '只填学校模板'})
        plan['brief']['font_policy'].update(template_use='fixed', template_requirement='school', basis='学校要求')
        outline = documents(plan)[0]
        self.assertIn('指定模板，保留原版式和用字', outline)
        self.assertIn('模板约束（school）', outline)

    def test_fixed_academic_and_template_roles_need_no_download_or_board(self):
        for mode in ('research', 'template', 'standard'):
            self.policy['mode'] = mode
            for stage in ('blind', 'native'):
                with self.subTest(mode=mode, stage=stage):
                    self.assertIs(validate_trials(self.plan, required=True, acquired=True, screening=stage),
                                  self.plan['font_trials'])

    def test_preserve_native_route_without_artificial_trials(self):
        native = {'brief': {'input_mode': 'existing_deck',
                            'font_policy': {'mode': 'template', 'basis': 'Fill the source PPTX'}}}
        self.assertIsNone(validate_trials(native, screening='native'))

    def test_no_open_competition_or_lettering_on_prescribed_roles(self):
        for mode in ('template', 'research', 'standard', 'creative'):
            self.policy['mode'] = mode
            for attempt in ('compared', 'limited', 'lettering'):
                self.title['mode'] = attempt
                with self.subTest(mode=mode, attempt=attempt), self.assertRaisesRegex(ValueError, 'preserve title'):
                    validate_trials(self.plan)

    def test_specified_does_not_launder_substitution_or_candidates(self):
        self.title['family'] = 'Fallback'
        with self.assertRaisesRegex(ValueError, 'prescribed family'):
            validate_trials(self.plan)
        self.title['family'] = 'Source Han Serif'
        self.title['screening'] = {}
        with self.assertRaisesRegex(ValueError, 'preserve title'):
            validate_trials(self.plan)

    def test_missing_policy_data_is_not_an_open_role(self):
        self.policy['families'].pop('title')
        with self.assertRaisesRegex(ValueError, 'record the prescribed'):
            validate_trials(self.plan)
        self.policy['mode'] = 'typo'
        with self.assertRaisesRegex(ValueError, 'font_policy.mode'):
            validate_trials(self.plan)

    def test_cannot_hide_used_roles(self):
        self.plan['font_trials'].pop('title')
        with self.assertRaisesRegex(ValueError, 'missing active'):
            validate_trials(self.plan)
        self.plan.pop('font_trials')
        with self.assertRaisesRegex(ValueError, 'active font_review'):
            validate_trials(self.plan)

    def test_cover_only_is_still_subject_to_creative_review(self):
        self.permit_cover()
        check_font_policy(self.plan)
        with self.assertRaisesRegex(ValueError, 'reference-led open choice'):
            validate_trials(self.plan, screening='blind')
        self.inside['font_review']['title'] = {}
        with self.assertRaisesRegex(ValueError, 'outside the permitted pages'):
            validate_trials(self.plan)

    def test_proposed_or_other_role_permission_is_not_enough(self):
        self.permit_cover()
        req = self.plan['requirements'][0]
        for origin, roles in [('proposed', ['title']), ('user', ['other'])]:
            req.update(origin=origin, font_roles=roles)
            with self.assertRaisesRegex(ValueError, 'user requirement'):
                validate_trials(self.plan)

    def test_approval_does_not_allow_artwork_or_unlock_body(self):
        self.permit_cover()
        self.title['mode'] = 'lettering'
        with self.assertRaisesRegex(ValueError, 'authorize artwork'):
            validate_trials(self.plan)
        self.plan['requirements'][0]['allow_lettering'] = True
        check_font_policy(self.plan)
        self.body['mode'] = 'compared'
        with self.assertRaisesRegex(ValueError, 'preserve body'):
            validate_trials(self.plan)

    def test_research_sources_do_not_lock_a_museum_tour(self):
        self.policy.update(mode='creative', basis='Museum tour', families={'body': 'Arial'})
        self.plan['content_intake'] = {'basis': {'kind': 'research'}}
        self.title['mode'] = 'compared'
        with self.assertRaisesRegex(ValueError, 'reference-led open choice'):
            validate_trials(self.plan, screening='native')

    def test_tourism_with_explicit_cover_only_permission_keeps_other_roles_closed(self):
        self.permit_cover()
        self.policy.update(mode='creative', basis='Tourism deck, only select the cover title')
        check_font_policy(self.plan)
        self.policy['families'].pop('body')
        self.body['mode'] = 'compared'
        with self.assertRaisesRegex(ValueError, 'preserve body'):
            validate_trials(self.plan)

    def test_checked_svg_still_needs_real_text_and_correct_family(self):
        trials = validate_trials(self.plan)
        svg = ET.fromstring('<svg><text data-ref-font-trial="body" font-family="Arial">12 mm</text></svg>')
        review = {'body': {'decision': 'retain', 'sample': '12 mm', 'observation': 'Unit stays on one line.'}}
        check_svg(svg, Path.cwd(), trials, 'data', review)
        svg[0].set('font-family', 'Unapproved')
        with self.assertRaisesRegex(ValueError, 'tested family'):
            check_svg(svg, Path.cwd(), trials, 'data', review)

    def test_outline_explicitly_exposes_scope_and_keeps_old_plans_readable(self):
        from plan_project import documents
        example = Path(__file__).resolve().parents[1] / 'references' / 'plan.example.json'
        plan = json.loads(example.read_text('utf-8-sig'))
        self.assertNotIn('## 用字范围', documents(plan)[0])
        plan['brief']['font_policy'] = self.policy
        outline = documents(plan)[0]
        self.assertIn('科研汇报', outline)
        self.assertIn('body 保留 Arial', outline)


if __name__ == '__main__':
    unittest.main()

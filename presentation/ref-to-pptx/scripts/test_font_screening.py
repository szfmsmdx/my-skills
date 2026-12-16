"""Regression fixtures for the input/receipt contracts. The fixtures are not visual judgments."""
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from font_screening import PROTOCOL, check_frozen_boards
from font_trials import check_type_direction, validate_trials


class Screening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(os.environ['FONT_TRIAL_TEST_DIR']) if 'FONT_TRIAL_TEST_DIR' in os.environ else Path(tempfile.mkdtemp(prefix='font-screening-'))
        cls.base.mkdir(parents=True, exist_ok=True)
        for sub in ('project', 'boards', 'reviews'):
            (cls.base/sub).mkdir(exist_ok=True)
        for name, shift in [('blind', 4), ('overview', 9), ('native-a', 28), ('native-b', 78)]:
            image = Image.new('RGB', (180, 50), 'white')
            draw = ImageDraw.Draw(image)
            draw.text((shift, 15), 'New leaf', fill='black')
            image.save(cls.base / ('boards/' + name + '.png'))
        Image.new('RGB', (180, 50), 'white').save(cls.base/'boards/blank.png')
        (cls.base/'boards/gallery.html').write_text('<figure><img src="overview.png"><figcaption>New leaf</figcaption></figure>', encoding='utf-8')

    def put(self, filename, data):
        path = self.base/filename
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        return sha256(path.read_bytes()).hexdigest()

    def setUp(self):
        self.key = {'A':'Alpha Serif', 'B':'Beta Script', 'C':'Gamma Book'}
        self.frozen = {'shortlist':['A'], 'key':self.key}
        self.blind = {'reviewer':'Reader 1', 'picks':['B'], 'reference_text':'Old leaf',
                      'board_sha256':sha256((self.base/'boards/blind.png').read_bytes()).hexdigest(),
                      'shortlist_sha256':self.put('reviews/frozen.json', self.frozen),
                      'observation':'The open counter and angled final stroke on B match the source.'}
        self.put('reviews/blind.json', self.blind)
        self.views = {'A':dict(screen='boards/native-a.png', similarity=3.5, similarity_reason='The upright serif holds the old stem.',
                               fit=4, fit_reason='The label leaves a quiet opening around the main photograph.'),
                      'B':dict(screen='boards/native-b.png', similarity=4.5, similarity_reason='The angled stroke follows the original taper.',
                               fit=3, fit_reason='Its long descender approaches the caption at projection size.')}
        self.native = {'reviewer':'Reader 2', 'views':self.views, 'winner':'A',
                       'tradeoff':'The caption clearance matters on this page; A keeps it while retaining the source stem.'}
        self.put('reviews/native.json', self.native)
        self.record = {'reference':'r1','reference_text':'Old leaf','overview':'boards/gallery.html',
                       'frozen_shortlist':'reviews/frozen.json','key':self.key,'blind_board':'boards/blind.png',
                       'blind_receipt':'reviews/blind.json','challenger':'B',
                       'challenge_reason':'The reader saw the tapered stroke the author had dismissed.',
                       'native':{'app':'Microsoft PowerPoint','receipt':'reviews/native.json'}}
        self.trial = {'mode':'compared','family':self.key['A'],'sample':'New leaf','effect':'Set the title against the leaf.',
                      'decision':'Retain the shape that resolves the native caption gap.', 'board':'boards/overview.png',
                      'board_sha256':sha256((self.base/'boards/overview.png').read_bytes()).hexdigest(),
                      'candidates':[{'family':family,'source':'https://fonts.example.invalid/fixture/'+code,'observation':'Observed the terminal in the specimen.'} for code,family in self.key.items()],
                      'screening':self.record}
        self.slide = {'id':'p01','font_review':{'title':{}}, 'reference_use':{'mode':'direct','pages':['r1']},'visuals':[],'requirements':[]}
        self.plan = {'brief':{'input_mode':'detailed_brief'},'content_intake':{'author':'Maker'},'slides':[self.slide],
                     'reference_selection':{'pages':{'r1':'Reference, p. 2'},'user_references':['r1']},
                     'requirements':[], 'font_trials':{'title':self.trial}}

    def check(self, stage='native'):
        return validate_trials(self.plan, self.base, screening=stage)

    def test_native_reader_can_retain_or_reverse_the_author_shortlist(self):
        self.check()
        self.native.update(winner='B', tradeoff='The projecting terminal carries the theme, and the caption can sit below the leaf.')
        self.trial['family'] = self.key['B']
        self.put('reviews/native.json', self.native)
        self.check()

    def test_author_can_build_native_contestants_before_the_native_receipt_exists(self):
        self.record['native']['receipt'] = 'reviews/absent-native.json'
        self.check('blind')
        validate_trials(self.plan, self.base)
        with self.assertRaisesRegex(ValueError,'missing or unreadable'):
            self.check()

    def test_normal_build_initializer_reaches_svg_preparation_before_any_native_receipt(self):
        import build_html
        physical=ImageFont.load_default(size=20)
        payload=getattr(physical, 'font_bytes', None)
        if not payload:
            self.skipTest('Pillow has no bundled desktop test face')
        font=self.base/'fixture-face.ttf'
        font.write_bytes(payload)
        self.trial['family']=self.key['A']=physical.getname()[0]
        self.trial['candidates'][0].update(family=self.key['A'],file=font.name,sha256=sha256(payload).hexdigest(),license='Bundled test fixture')
        self.blind['shortlist_sha256']=self.put('reviews/frozen.json',self.frozen)
        self.put('reviews/blind.json',self.blind)
        self.record['native']['receipt']='reviews/absent-native.json'
        self.put('probe-plan.json',self.plan)
        self.put('probe-profile.json',{'canvas':[320,180],'typography':{'title':{'family':self.key['A']}}})
        self.put('probe-spec.json',{'profile':'probe-profile.json','plan':'probe-plan.json','slides':[{'id':'p01','svg':'unused.svg'}]})
        class ReachedSVGPreparation(Exception):
            pass
        with patch.object(build_html,'validate_plan',side_effect=lambda plan,**keywords:plan), patch.object(build_html,'require_content_review'), \
                patch.object(build_html,'page_style',side_effect=ReachedSVGPreparation):
            with self.assertRaises(ReachedSVGPreparation):
                build_html.initialize(self.base/'probe-spec.json',self.base/'does-not-need-output')
            del self.trial['screening']
            self.put('probe-plan.json',self.plan)
            with self.assertRaisesRegex(ValueError,'reference-led open choice'):
                build_html.initialize(self.base/'probe-spec.json',self.base/'does-not-need-output')

    def test_missing_screening_and_missing_nomination_both_still_gate_new_work(self):
        del self.trial['screening']
        del self.plan['reference_selection']['user_references']
        for stage in ('blind','native'):
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError,'reference-led open choice'):
                self.check(stage)
        validate_trials(self.plan, self.base, screening=None)
        self.slide['reference_use'] = {'mode':'extend','pages':[]}
        self.check()

    def test_missing_font_role_cannot_hide_in_an_empty_table(self):
        self.plan['font_trials'] = {}
        with self.assertRaisesRegex(ValueError, 'missing its font trial'):
            self.check()

    def test_fixed_academic_roles_and_non_font_accents_remain_valid(self):
        del self.trial['screening']
        self.trial.update(mode='specified',basis='Preserve the department master title typeface.')
        self.check()
        self.trial['mode'] = 'compared'
        self.slide['reference_use'].update(mode='adapt',scope='accent',scope_basis='仅借蓝灰色背景，不取题字、字体或笔迹。')
        self.check()
        self.slide['reference_use']['scope_basis'] = '仅借题签四字收笔，其他元素另作。'
        with self.assertRaisesRegex(ValueError, 'reference-led open choice'):
            self.check()
        self.plan['brief']['input_mode'] = 'existing_deck'
        self.check()

    def test_direct_and_adapt_can_explicitly_borrow_only_composition_or_colour(self):
        del self.trial['screening']
        for mode in ('direct','adapt'):
            self.slide['reference_use'].update(mode=mode, font_roles=[], scope_basis='Borrow only the palette and composition.')
            self.check()
        self.slide['reference_use']['scope_basis']='Borrow the lettering and the palette.'
        with self.assertRaisesRegex(ValueError,'conflicts'):
            self.check()

    def test_existing_deck_can_reopen_one_role_with_an_explicit_screening(self):
        self.plan['brief']['input_mode']='existing_deck'
        self.plan['font_trials']['body']={'mode':'specified','sample':'Acquired data','family':'Department Face',
                                         'decision':'Keep the locked face.','effect':'Label a plot.','basis':'Existing lab master.'}
        self.slide['font_review']['body']={}
        self.check()
        self.record['native']['receipt']='reviews/absent-native.json'
        with self.assertRaisesRegex(ValueError,'missing or unreadable'):
            self.check()

    def test_independent_reader_and_unopened_shortlist_are_bound(self):
        for key,value,pattern in [('reviewer',' Maker ','independent'),('shortlist_sha256','0'*64,'unopened'),
                                  ('board_sha256','0'*64,'anonymous board'),('reference_text','New leaf','different reference'),
                                  ('shortlist',['A'],'pre-reveal'),('picks',['unknown'],'anonymous IDs')]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, pattern):
                self.put('reviews/blind.json', {**self.blind,key:value})
                self.check()

    def test_detached_native_digest_may_arrive_after_the_candidate_pptx(self):
        self.record['blind_receipt_sha256']=sha256((self.base/'reviews/blind.json').read_bytes()).hexdigest()
        self.record['native']['receipt_sha256_file']='reviews/native.sha256'
        self.check('blind')
        path=self.base/'reviews/native.sha256'
        path.write_text('0'*64,encoding='ascii')
        with self.assertRaisesRegex(ValueError,'detached SHA-256'):
            self.check()
        path.write_text(sha256((self.base/'reviews/native.json').read_bytes()).hexdigest()+'  native.json\n',encoding='ascii')
        self.check()

    def test_real_elimination_is_measured_against_author_even_if_first_blind_pick(self):
        self.check()
        self.record['challenger'] = 'A'
        with self.assertRaisesRegex(ValueError, 'actual elimination'):
            self.check()
        self.record['challenger'] = 'C'
        with self.assertRaisesRegex(ValueError, 'native comparison'):
            self.check()

    def test_all_eligible_faces_advanced_needs_an_independent_explanation(self):
        self.frozen['shortlist'] = list(self.key)
        self.blind['shortlist_sha256'] = self.put('reviews/frozen.json', self.frozen)
        self.put('reviews/blind.json', self.blind)
        del self.record['challenger']
        with self.assertRaisesRegex(ValueError,'no_challenger_reason'):
            self.check()
        self.native['no_challenger_reason']='All eligible faces went forward after the library search excluded unreadable character coverage.'
        self.put('reviews/native.json',self.native)
        self.check()

    def test_blank_drawings_missing_sources_broken_paths_and_names_on_the_blind_board(self):
        for board,pattern in [('boards/blank.png','blank'),('../not-inside.png','inside'),('https://example.com/board.png','readable|local|inside')]:
            with self.subTest(board=board), self.assertRaisesRegex(ValueError,pattern):
                self.record['overview'] = board
                self.check()
        self.record['overview'] = 'boards/gallery.html'
        self.trial['candidates'][2]['source'] = 'local'
        with self.assertRaisesRegex(ValueError,'trace each anonymous specimen'):
            self.check()
        self.record['discovery']='reviews/discovery.json'
        self.put(self.record['discovery'],{'candidates':[{'id':ident,'family':family,'source':'The Example Font Library'} for ident,family in self.key.items()]})
        self.check()
        self.record['blind_board']='boards/leaked.html'
        (self.base/self.record['blind_board']).write_text('<img src="blind.png"><span>Beta Script</span>',encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'reveals a candidate'):
            self.check()

    def test_native_scores_and_winner_cannot_be_replaced_by_a_total(self):
        for key,value,pattern in [('similarity',True,'independently'),('fit',float('nan'),'independently'),
                                  ('similarity',5.5,'independently'),('fit_reason','','concrete description'),
                                  ('similarity_reason',self.views['A']['fit_reason'],'separately')]:
            report=deepcopy(self.native)
            report['views']['A'][key]=value
            with self.subTest(key=key,value=value), self.assertRaisesRegex(ValueError,pattern):
                self.put('reviews/native.json', report)
                self.check()
        for key,value,pattern in [('reviewer','Maker','independent'),('winner','C','native winner'),('tradeoff','','tradeoff'),
                                  ('tradeoff','A 的总分最高。','highest total')]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,pattern):
                self.put('reviews/native.json',{**self.native,key:value})
                self.check()

    def test_same_native_image_needs_two_distinct_measured_panels(self):
        self.views['B']['screen']=self.views['A']['screen']
        self.put('reviews/native.json',self.native)
        with self.assertRaisesRegex(ValueError,'identical screen pixels'):
            self.check()
        with Image.open(self.base/'boards/native-a.png') as left, Image.open(self.base/'boards/native-b.png') as right:
            board=Image.new('RGB',(360,50),'white')
            board.paste(left); board.paste(right,(180,0)); board.save(self.base/'boards/contact.png')
        self.views['A'].update(screen='boards/contact.png', region=[0,0,.5,1])
        self.views['B'].update(screen='boards/contact.png', region=[.5,0,.5,1])
        self.put('reviews/native.json',self.native)
        self.check()

    def test_round_can_return_from_blind_or_native_without_naming_a_fake_winner(self):
        self.put('reviews/native.json',{**self.native,'winner':'reopen'})
        del self.trial['family']
        with self.assertRaisesRegex(ValueError,'reopen the search'):
            self.check()
        self.put('reviews/blind.json',{**self.blind,'picks':[],'verdict':'reopen'})
        with self.assertRaisesRegex(ValueError,'blind reader found no suitable'):
            self.check('blind')

    def test_shared_roles_are_once_per_direction_and_repeated_shortlists_trigger_review(self):
        self.plan['slides'].append(dict(self.slide,id='p02'))
        self.check()
        alternative=deepcopy(self.trial)
        self.plan['font_trials']['caption']=alternative
        self.plan['slides'][-1]['font_review']={'caption':{}}
        self.check()
        alternative['screening']['direction']='Fine captions around a chart'
        with self.assertRaisesRegex(ValueError,'reuse_review'):
            self.check()
        self.native['reuse_review']='The same open counter survives the caption scale and preserves the orientation against the chart.'
        self.put('reviews/native.json',self.native)
        self.check()

    def test_existing_shortlist_file_can_trigger_cross_project_reinspection(self):
        self.put('reviews/previous.json',{'old-a':self.key['A']})
        self.record['prior_shortlists']=[{'direction':'A geometric science report','file':'reviews/previous.json'}]
        self.check('blind')
        with self.assertRaisesRegex(ValueError,'reuse_review'):
            self.check()
        self.native['reuse_review']='The terminal that ordered the chart still fits beside this caption at a smaller size.'
        self.put('reviews/native.json',self.native)
        self.check()

    def test_frozen_html_board_cannot_silently_change_linked_image_pixels(self):
        self.record['overview']='boards/linked.html'
        relative='boards/linked.png'
        (self.base/self.record['overview']).write_text('<img src="linked.png">',encoding='utf-8')
        (self.base/relative).write_bytes((self.base/'boards/native-a.png').read_bytes())
        first={}
        validate_trials(self.plan,self.base,screening_evidence=first)
        build={'font_screening_inputs':{'title':first['title']['blind']}}
        check_frozen_boards(self.plan,build,first)
        (self.base/relative).write_bytes((self.base/'boards/native-b.png').read_bytes())
        second={}
        validate_trials(self.plan,self.base,screening='native',screening_evidence=second)
        with self.assertRaisesRegex(ValueError,'changed since'):
            check_frozen_boards(self.plan,build,second)

    def test_only_one_eligible_face_can_be_reviewed_in_the_documented_limited_route(self):
        self.trial.update(mode='limited',basis='Only one face covers the documented source words and target words.',
                          search='The other faces in the collection have missing glyphs.')
        self.record['key']={'A':self.key['A']}
        self.frozen['key']=self.record['key']
        self.blind.update(picks=['A'],shortlist_sha256=self.put('reviews/frozen.json', self.frozen))
        self.put('reviews/blind.json',self.blind)
        self.record.pop('challenger')
        self.native['no_challenger_reason']='Checked the coverage exclusions for the regional characters.'
        self.native['views']={'A':self.views['A']}
        self.put('reviews/native.json',self.native)
        self.check()

    def office_file(self, style, weight):
        try:
            from fontTools.ttLib import TTFont
        except ImportError:
            self.skipTest('Generating test faces requires fontTools')
        prototype = getattr(ImageFont.load_default(size=20), 'font_bytes', None)
        if not prototype:
            self.skipTest('Generating test faces requires the bundled Pillow test font')
        path = self.base/f'face-{style}-{weight}.ttf'
        with TTFont(BytesIO(prototype)) as font:
            names = {1:self.key['A'], 2:style, 4:self.key['A']+' '+style, 6:'AlphaSerif-'+style}
            for record in font['name'].names:
                if record.nameID in names:
                    record.string = names[record.nameID].encode(record.getEncoding())
            font['OS/2'].usWeightClass=weight
            font['OS/2'].fsSelection=32 if style == 'Bold' else 64
            font['head'].macStyle=1 if style == 'Bold' else 0
            font.save(path)
        return {'file':path.name, 'sha256':sha256(path.read_bytes()).hexdigest(), 'license':'Local regression fixture'}

    def face_pair(self, weight=400):
        regular=self.office_file('Regular',400)
        bold=self.office_file('Bold',weight)
        self.trial['candidates'][0].update(regular)
        other=deepcopy(self.trial)
        other['candidates'][0].update(bold)
        self.plan['font_trials']['secondary']=other
        self.slide['font_review']['secondary']={}
        other['screening']['native']['receipt']='reviews/secondary.json'
        second=deepcopy(self.native)
        self.put('reviews/secondary.json',second)
        return regular,bold,second

    def add_face_check(self, face, view):
        source=self.base/face['file']
        board=self.base/'boards'/(source.stem+'-native-check.png')
        canvas=Image.new('RGB',(360,50),'white')
        ImageDraw.Draw(canvas).text((5,12),'New leaf',font=ImageFont.truetype(str(source),18),fill='black')
        native=self.base/view['screen']
        with Image.open(native) as screen:
            canvas.paste(screen,(180,0))
        canvas.save(board)
        view['screen_sha256']=sha256(native.read_bytes()).hexdigest()
        view['face_check']={'verdict':'match','font_sha256':face['sha256'],'sample':'New leaf',
                            'board':board.relative_to(self.base).as_posix(),'board_sha256':sha256(board.read_bytes()).hexdigest(),
                            'observation':'Compared the stem width and the shape of the terminal in the two renderings.'}

    def test_ambiguous_native_faces_across_roles_need_only_their_own_checked_images(self):
        regular,bold,second=self.face_pair()
        self.check('blind')
        with self.assertRaisesRegex(ValueError,r'title.*views\.A.*secondary.*views\.A') as missing:
            self.check()
        self.assertNotIn('views.B',str(missing.exception))
        self.add_face_check(regular,self.native['views']['A'])
        self.put('reviews/native.json',self.native)
        with self.assertRaisesRegex(ValueError,r'secondary.*views\.A'):
            self.check()
        self.add_face_check(bold,second['views']['A'])
        self.put('reviews/secondary.json',second)
        self.check()
        proof=second['views']['A']['face_check']
        for field,bad,reason in [('font_sha256',regular['sha256'],'desktop font'),('board_sha256','0'*64,'board_sha256'),
                                 ('sample','Old leaf','actual native trial words'),
                                 ('previous_screen_sha256',second['views']['A']['screen_sha256'],'previously reported')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError,reason):
                report=deepcopy(second); report['views']['A']['face_check']={**proof,field:bad}
                self.put('reviews/secondary.json',report); self.check()

    def test_same_underlying_file_regular_weights_and_unscored_font_are_unaffected(self):
        regular,_,_=self.face_pair(weight=700)
        self.check()  # The named styles have distinguishable nominal weights.
        self.plan['font_trials']['secondary']['candidates'][0].update(regular)
        self.check()  # Same physical face reused for both roles.
        self.trial['candidates'][2].update(self.office_file('Bold',400),family='Alpha Serif Bold')
        self.record['key']['C']=self.trial['candidates'][2]['family']
        self.blind['shortlist_sha256']=self.put('reviews/frozen.json',self.frozen)
        self.put('reviews/blind.json',self.blind)
        self.plan['font_trials']['secondary']['screening']['key']=self.record['key']
        self.plan['font_trials']['secondary']['candidates'][2].update(self.trial['candidates'][2])
        self.check()  # The ambiguous face is in the catalogue, never in native.views.

    def test_different_public_face_names_masking_one_office_family_in_one_trial(self):
        self.trial['candidates'][0].update(self.office_file('Regular',400))
        self.trial['candidates'][1].update(self.office_file('Bold',400),family='Alpha Serif Bold')
        self.key['B']='Alpha Serif Bold'
        self.blind['shortlist_sha256']=self.put('reviews/frozen.json', self.frozen)
        self.put('reviews/blind.json',self.blind)
        with self.assertRaisesRegex(ValueError,r'title.*views\.A.*title.*views\.B'):
            self.check()

    def test_recorded_wrong_or_unverified_native_face_cannot_be_scored(self):
        for status in ('wrong-face','unverified'):
            current=deepcopy(self.native)
            current['views']['B']={'face_check':{'verdict':status,'observation':'The projected strokes have not been matched.'}}
            self.put('reviews/native.json',current)
            with self.subTest(status=status), self.assertRaisesRegex(ValueError,'cannot receive scores'):
                self.check()
        self.put('reviews/native.json',self.native)
        self.record['native']['previous_receipt']='reviews/face-return.json'
        self.put('reviews/face-return.json',{'views':{'A':{'face_check':{'verdict':'wrong-face'},'screen_sha256':'a'*64}}})
        with self.assertRaisesRegex(ValueError,'resolve the recorded face issue'):
            self.check()
        font=self.office_file('Regular',400)
        self.trial['candidates'][0].update(font)
        self.add_face_check(font,self.views['A'])
        self.put('reviews/native.json',self.native)
        self.check()
        self.put('reviews/face-return.json',{'views':{'A':{'face_check':{'verdict':'wrong-face'},'screen_sha256':self.views['A']['screen_sha256']}}})
        with self.assertRaisesRegex(ValueError,'replace the screenshot'):
            self.check()

    def test_complete_normal_finalization_requires_the_native_receipt(self):
        import review_gate
        self.put('project/plan.json',self.plan)
        self.put('project/style-profile.json',{})
        self.put('visual-review.json',{})
        self.put('export-manifest.json',{'pptx':'fixture-only.pptx','pptx_sha256':'f'*64})
        build={'font_screening_protocol':PROTOCOL,'photo_plan_base':'.','canvas':[180,50],
               'pages':[{'page':1,'id':'p01'}],'build_digest':'test'}
        with ExitStack() as st:
            for name in ('require','verify_authored_content','require_current_poster_outline','check_current_export','native_requirements'):
                st.enter_context(patch.object(review_gate,name))
            st.enter_context(patch.object(review_gate,'verify_manifest',return_value=build))
            st.enter_context(patch.object(review_gate,'verify',return_value={'status':'passed'}))
            st.enter_context(patch.object(review_gate,'require_pilots',return_value={}))
            st.enter_context(patch('delivery_scope.check',return_value={'page_ids':['p01']}))
            result=review_gate.finalize(self.base)
            self.assertEqual('passed',result['status'])
            self.assertIn('font_screening_sha256',result)
            self.record['native']['receipt']='reviews/absent-native.json'
            self.put('project/plan.json',self.plan)
            with self.assertRaisesRegex(ValueError,'missing or unreadable'):
                review_gate.finalize(self.base)
            self.assertEqual('rejected', json.loads((self.base/'delivery-report.json').read_text(encoding='utf-8'))['status'])

    def test_normal_preflight_allows_pilot_and_gates_expansion(self):
        import authoring_gate
        self.record['native']['receipt']='reviews/absent-native.json'
        self.plan['slides'].append({**self.slide,'id':'p02'})
        self.plan['brief']['pilot_pages']=['p01']
        with patch.object(authoring_gate,'validate_plan'), patch.object(authoring_gate,'require_page_plan'):
            self.assertEqual('allowed',authoring_gate.check(self.plan,self.base,self.base,'pilot',['p01'])['status'])
            with self.assertRaisesRegex(ValueError,'missing or unreadable'):
                authoring_gate.check(self.plan,self.base,self.base,'full')
            self.record['native']['receipt']='reviews/native.json'
            self.assertEqual('allowed',authoring_gate.check(self.plan,self.base,self.base,'full')['status'])


class Direction(unittest.TestCase):
    def setUp(self):
        self.quote='Use only the two expressive faces for the cover title.'
        self.trial={'mode':'compared','family':'Vivid','candidates':[
            dict(family='Vivid',type_class='Kai',expressive=True),dict(family='Wide',type_class='Kai',expressive=True)],
            'style_exception':{'kind':'user','quote':self.quote,'detail':'The reclining final stroke carries the title.'}}
        self.direction={'basis':'Original museum type direction','roles':['title'],'preferred':['Kai'], 'user_quotes':{'title':self.quote}}
        self.slide={'id':'p01','font_review':{'title':{}},'reference_use':{'mode':'direct','pages':['r1']},'requirements':['permission']}
        self.plan={'brief':{'type_direction':self.direction},'slides':[self.slide],'font_trials':{'title':self.trial},'requirements':[]}

    def check(self):
        check_type_direction(self.plan,self.plan['font_trials'])

    def test_explicitly_expressive_shortlist_is_legitimate(self):
        self.check()

    def test_fixed_school_face_can_share_a_deck_level_type_direction(self):
        self.plan['font_trials']['title']={'mode':'specified','family':'University Serif','basis':'The university master title.'}
        self.check()

    def test_concrete_original_lettering_can_also_support_expressive_neighbours(self):
        self.trial['style_exception']={'kind':'reference','source':'r1','region':[.1,.1,.3,.2],
                                       'detail':'The original title has visibly broad, rising final strokes.'}
        self.check()
        del self.trial['style_exception']
        with self.assertRaisesRegex(ValueError,'style_exception'):
            self.check()

    def test_two_references_can_be_scoped_separately_on_one_page(self):
        self.slide['reference_use'].update(pages=['colour','r1'],font_roles={'colour':[],'r1':['title']},
                                           scope_basis='The first sheet sets the palette; the second provides the title lettering.')
        self.trial['style_exception']={'kind':'reference','source':'colour','region':[.1,.1,.3,.2],'detail':'Visible brush turn.'}
        with self.assertRaisesRegex(ValueError,'actually used for the lettering'):
            self.check()
        self.trial['style_exception']['source']='r1'
        self.check()

    def test_inferred_requirement_cannot_authorize_the_exception_even_if_copied(self):
        self.plan['requirements']=[{'id':'permission','text':self.quote,'origin':'inferred','scope':'pages','font_roles':['title']}]
        with self.assertRaisesRegex(ValueError,'exact user instruction'):
            self.check()

    def test_user_permission_is_scoped_to_its_real_role_and_page(self):
        self.direction['user_quotes']={'caption':self.quote}
        self.plan['requirements']=[{'id':'permission','text':self.quote,'origin':'user','scope':'pages','font_roles':['caption']}]
        with self.assertRaisesRegex(ValueError,'exact user instruction'):
            self.check()
        self.plan['requirements'][0]['font_roles'].append('title')
        self.check()
        self.slide['requirements']=[]
        with self.assertRaisesRegex(ValueError,'exact user instruction'):
            self.check()

    def test_palette_is_not_lettering_but_an_actual_lettering_accent_is_valid(self):
        for item in ('Plain','Normal'):
            self.trial['candidates'].append(dict(family=item,type_class='Kai',expressive=False))
        self.trial['style_exception']={'kind':'reference','source':'r1','region':[.1,.1,.3,.2],'detail':'The stroke opens into the title line.'}
        self.slide['reference_use'].update(mode='adapt',scope='accent',scope_basis='Only the palette, not the lettering.')
        with self.assertRaisesRegex(ValueError,'actually used for the lettering'):
            self.check()
        self.slide['reference_use']['scope_basis']='仅借题签四字的收笔。保留“乘”的外张笔画与“登”的阔脚。'
        self.check()


if __name__ == '__main__':
    unittest.main()

"""Bind the authored type choices to role-specific specimens and actual SVG objects."""
from hashlib import sha256
from io import BytesIO
import re
from urllib.parse import urlsplit

from font_screening import check_screenings, desktop_face, role_references, role_slides
from visual_system import mapping, require_text


TRIAL = 'data-ref-font-trial'
XLINK = '{http://www.w3.org/1999/xlink}href'
MODES = {'compared', 'specified', 'limited', 'lettering'}


def verify_style_exception(trial, role, plan):
    from reference_fidelity import require_region

    label = f'font_trials.{role}.style_exception'
    reason = mapping(trial.get('style_exception'), label)
    require_text(reason.get('detail'), label + '.detail (the specific letterform justified in this role)')
    if reason.get('kind') == 'user':
        quote = reason.get('quote')
        require_text(quote, label + '.quote (the actual instruction about this lettering)')
        brief = plan.get('brief', {})
        captured = mapping((brief.get('type_direction') or {}).get('user_quotes', {}), 'brief.type_direction.user_quotes')
        matches = [item for item in plan.get('requirements', []) if isinstance(item, dict) and item.get('text') == quote]
        pages = role_slides(plan, role)
        applicable = [item for item in matches if item.get('origin') == 'user' and
                      ('font_roles' not in item or (isinstance(item['font_roles'], list) and role in item['font_roles'])) and
                      (item.get('scope') == 'deck' or
                      (item.get('scope') == 'pages' and pages and all(item.get('id') in page.get('requirements', []) for page in pages)))]
        if (matches and not applicable) or (quote != captured.get(role) and not any(
                isinstance(item.get('font_roles'), list) and role in item['font_roles'] for item in applicable)):
            raise ValueError(f'{label}: use the exact user instruction for this role, recorded in user_quotes or a user requirement with font_roles')
    elif reason.get('kind') == 'reference':
        source = reason.get('source')
        require_text(source, label + '.source')
        if source not in role_references(plan, role):
            raise ValueError(f'{label}: identify a reference actually used for the lettering in this role')
        require_region(reason.get('region'), label + '.region')
    else:
        raise ValueError(f'{label}: identify the user instruction or original lettering supporting the exception')


def check_type_direction(plan, trials):
    direction = plan.get('brief', {}).get('type_direction')
    roles, preferred = [], []
    if direction is not None:
        direction = mapping(direction, 'brief.type_direction')
        require_text(direction.get('basis'), 'brief.type_direction.basis')
        roles, preferred = direction.get('roles'), direction.get('preferred')
        for key, values in (('roles', roles), ('preferred', preferred)):
            if (not isinstance(values, list) or not values or
                    any(not isinstance(v, str) or not v.strip() for v in values) or len(set(values)) != len(values)):
                raise ValueError(f'brief.type_direction.{key} must list distinct roles or type classes')
        if set(roles) - trials.keys():
            raise ValueError('brief.type_direction.roles must identify real font trials')
    active = {role for slide in plan.get('slides', []) for role in (slide.get('font_review') or {})}
    for role, trial in trials.items():
        if active and role not in active and 'screening' in trial:
            continue  # Local revisions retain past trial records under their original IDs.
        if trial.get('mode') == 'specified' and not trial.get('candidates') and not trial.get('expressive'):
            continue  # A concrete locked face has no open class/expressiveness contest.
        chosen = next((c for c in trial.get('candidates', []) if c['family'].strip().casefold() ==
                       trial.get('family', '').strip().casefold()), trial)
        scoped = role in roles
        exception = chosen.get('expressive') is True or (scoped and chosen.get('type_class') not in preferred)
        if exception:
            verify_style_exception(trial, role, plan)
        if scoped:
            choices = trial.get('candidates') or [chosen]
            for item in choices:
                require_text(item.get('type_class'), f'{role}.type_class')
                if type(item.get('expressive')) is not bool:
                    raise ValueError(f'{role}: judge the actual specimens as restrained or expressive')
            if trial['mode'] == 'compared' and not exception and 'screening' not in trial:
                appropriate = [c for c in choices if not c['expressive'] and c['type_class'] in preferred]
                if len(appropriate) < 2:
                    raise ValueError(f'{role}: compare two restrained options inside the requested type direction on the actual words')


def verify_candidate_file(candidate, base, sample, winner):
    from PIL import ImageFont
    from reference_fidelity import checked_bytes

    path, index = desktop_face(candidate, base)
    data = checked_bytes(path, candidate.get('sha256'), 'candidate font')
    try:
        font = ImageFont.truetype(BytesIO(data), 48, index=index)
    except OSError as error:
        raise ValueError(f'Cannot open font candidate {path.name}') from error
    # A typeface can have distinct English and East Asian family names.
    family, style = font.getname()
    names = {family.casefold(), f'{family} {style}'.casefold()}
    if candidate['family'].casefold() not in names:
        try:
            from fontTools.ttLib import TTFont
        except ImportError:
            pass
        else:
            with TTFont(BytesIO(data), fontNumber=index) as face:
                names.update(n.toUnicode().casefold() for n in face['name'].names
                             if n.nameID in (1, 4, 6, 16))
    if candidate['family'].casefold() not in names:
        raise ValueError(f'{path.name} identifies itself as {family} {style}, not the trial candidate')
    if winner:
        missing = font.getmask(chr(0x10FFFF))
        signature = (missing.size, bytes(missing))
        for char in sorted(set(c for c in sample if c.isalnum())):
            glyph = font.getmask(char)
            if (glyph.size, bytes(glyph)) == signature:
                raise ValueError(f'{path.name} lacks sample character {char}; test another face or an explicit mixed run')


DOMAIN_MODES = {'stem': 'research', 'humanities': 'creative', 'arts': 'creative', 'general': 'standard'}
TEMPLATE_USES = ('none', 'reference', 'partial', 'fixed')


def resolve_font_mode(plan):
    """Resolve declared intent, without guessing it from filenames, keywords or source research."""
    field = 'brief.font_policy'
    policy = mapping(plan['brief']['font_policy'], field)
    mode = policy.get('mode')
    if not any(k in policy for k in ('domain', 'template_use', 'template_requirement', 'mode_requirement')):
        # Existing projects already chose their route. Never silently unlock a legacy template.
        if mode not in ('research', 'template', 'standard', 'creative'):
            raise ValueError(f'{field}.mode must be research, template, standard or creative')
        return mode

    domain = policy.get('domain')
    if not isinstance(domain, str) or domain not in DOMAIN_MODES:
        raise ValueError(f'{field}.domain must be stem, humanities, arts or general')
    use = policy.get('template_use')
    if use not in TEMPLATE_USES:
        raise ValueError(f'{field}.template_use must be none, reference, partial or fixed')

    def user_instruction(key, *, page_scope=False):
        ident = policy.get(key)
        require_text(ident, f'{field}.{key} (user requirement ID)')
        matches = [req for req in plan.get('requirements', []) if req.get('id') == ident]
        req = matches[0] if len(matches) == 1 else {}
        if req.get('origin') != 'user':
            raise ValueError(f'{field}.{key} needs the actual user instruction')
        require_text(req.get('text'), f'{field}.{key} (original instruction)')
        if req.get('scope') == 'deck':
            return
        if (page_scope and req.get('scope') == 'pages'
                and any(ident in s.get('requirements', []) for s in plan.get('slides', []))):
            return
        raise ValueError(f'{field}.{key} cannot extend a page instruction to the whole deck')

    if use in ('fixed', 'partial'):
        user_instruction('template_requirement', page_scope=use == 'partial')
    elif 'template_requirement' in policy:
        raise ValueError(f'{field}: declare partial or fixed for a binding template instruction')
    if use == 'fixed':
        if mode not in (None, 'template') or 'mode_requirement' in policy:
            raise ValueError(f'{field}: a fixed template takes precedence, use open_roles for exceptions')
        return 'template'
    if mode == 'template':
        raise ValueError(f'{field}: a reference or local constraint cannot lock the whole template')

    default = DOMAIN_MODES[domain]
    if 'mode' not in policy:
        if 'mode_requirement' in policy:
            raise ValueError(f'{field}: record the requested mode with mode_requirement')
        return default
    if mode not in ('research', 'standard', 'creative'):
        raise ValueError(f'{field}.mode must name a presentation style')
    if mode != default or 'mode_requirement' in policy:
        user_instruction('mode_requirement')
    return mode


def check_font_policy(plan):
    """Enforce the declared brief, never guess intent from the topic or research sources."""
    brief = plan.get('brief') or {}
    if 'font_policy' not in brief:
        return  # Legacy plans and native round trips need no invented selection records.
    field = 'brief.font_policy'
    policy = mapping(brief['font_policy'], field)
    mode = resolve_font_mode(plan)
    require_text(policy.get('basis'), field + '.basis')
    fixed = mapping(policy.get('families', {}), field + '.families')
    opened = mapping(policy.get('open_roles', {}), field + '.open_roles')
    for role, family in fixed.items():
        require_text(role, field + '.families role')
        require_text(family, f'{field}.families.{role}')
    if fixed.keys() & opened.keys():
        raise ValueError(f'{field}: split locked and open uses into separate role IDs')

    slides = plan.get('slides', [])
    active = {role for slide in slides for role in (slide.get('font_review') or {})}
    approvals = {}
    for role, req_id in opened.items():
        require_text(role, field + '.open_roles role')
        require_text(req_id, f'{field}.open_roles.{role}')
        matches = [r for r in plan.get('requirements', []) if r.get('id') == req_id]
        req = matches[0] if len(matches) == 1 else {}
        if (req.get('origin') != 'user' or req.get('scope') not in ('deck', 'pages') or
                not isinstance(req.get('font_roles'), list) or role not in req['font_roles']):
            raise ValueError(f'{field}: {role} needs a user requirement naming this font role')
        require_text(req.get('text'), f'{field}: original user instruction for {role}')
        if req['scope'] == 'pages':
            permitted = [s for s in slides if req_id in s.get('requirements', [])]
            if not permitted or any(role in (s.get('font_review') or {}) and req_id not in s.get('requirements', [])
                                    for s in slides):
                raise ValueError(f'{field}: {role} is outside the permitted pages of {req_id}')
        approvals[role] = req

    # Planning can precede the first specimen. The native template path never needs a board.
    if plan.get('font_trials') is None:
        return
    trials = mapping(plan['font_trials'], 'font_trials')
    for role in active - trials.keys():
        raise ValueError(f'{field}: missing active trial for {role}')
    for role, trial in trials.items():
        if active and role not in active and brief.get('input_mode') == 'existing_deck':
            continue  # Archived trials are not used by any current page.
        trial = mapping(trial, f'font_trials.{role}')
        if role in approvals:
            if approvals[role]['scope'] == 'pages' and role not in active:
                raise ValueError(f'{field}: bind {role} to the permitted pages in font_review')
            if trial.get('mode') == 'lettering' and approvals[role].get('allow_lettering') is not True:
                raise ValueError(f'{field}: choosing a font for {role} does not authorize artwork')
            continue
        if mode == 'creative' and not opened and role not in fixed:
            continue
        if trial.get('mode') != 'specified' or any(
                key in trial for key in ('screening', 'candidates', 'artwork_basis', 'board')):
            raise ValueError(f'{field}: preserve {role} as specified without a font contest or artwork')
        if role not in fixed:
            raise ValueError(f'{field}.families: record the prescribed family for {role}')
        require_text(trial.get('family'), f'font_trials.{role}.family')
        if trial['family'].strip().casefold() != fixed[role].strip().casefold():
            raise ValueError(f'{field}: {role} must keep the prescribed family {fixed[role]}')


def validate_trials(plan, base=None, *, required=False, acquired=False, screening='auto', screening_base=None,
                    screening_evidence=None, only=None):
    check_font_policy(plan)
    if screening == 'auto':
        screening = 'blind' if base is not None else None
    records = plan.get('font_trials')
    if records is None and 'font_policy' in (plan.get('brief') or {}) and any(
            slide.get('font_review') for slide in plan.get('slides', [])):
        raise ValueError('Record the prescribed or approved font for each active font_review role')
    if records is None and not required and plan.get('brief', {}).get('type_direction') is None:
        if screening and (plan.get('brief') or {}).get('input_mode') != 'existing_deck' and any(
                role_references(plan, role) for slide in plan.get('slides', []) for role in slide.get('font_review', {})):
            raise ValueError('A referenced lettering role is missing its font trials')
        return None
    trials = mapping(records, 'font_trials (actual-text font specimens by role)')
    if screening and (plan.get('brief') or {}).get('input_mode') != 'existing_deck':
        for slide in plan.get('slides', []):
            for role in (slide.get('font_review') or {}).keys() - trials.keys():
                if role_references(plan, role):
                    raise ValueError(f'A referenced lettering role is missing its font trial: {role}')
    check_screenings(plan, trials, screening_base or base, stage=screening, evidence=screening_evidence, only=only)
    for role, trial in trials.items():
        if only is not None and role not in only:
            continue
        field = f'font_trials.{role}'
        trial = mapping(trial, field)
        mode = trial.get('mode')
        if not isinstance(mode, str) or mode not in MODES:
            raise ValueError(f'{field} needs mode compared, specified, limited or lettering')
        for key in ('sample', 'effect', 'decision'):
            require_text(trial.get(key), f'{field}.{key}')
        if mode != 'lettering':
            require_text(trial.get('family'), f'{field}.family')
        if mode == 'specified':
            require_text(trial.get('basis'), f'{field}.basis (user, brand, preserved template or shared type specification)')
            continue
        if mode == 'limited':
            require_text(trial.get('basis'), f'{field}.basis (source or editability constraint)')
            require_text(trial.get('search'), f'{field}.search (attempt and result)')
        direct_artwork = mode == 'lettering' and 'artwork_basis' in trial
        if direct_artwork:
            require_text(trial['artwork_basis'], f'{field}.artwork_basis (the glyph or text-image relation requiring artwork)')
        require_text(trial.get('board'), f'{field}.board')
        fingerprint = trial.get('board_sha256', '')
        if not isinstance(fingerprint, str) or not re.fullmatch(r'[0-9a-f]{64}', fingerprint):
            raise ValueError(f'{field}.board_sha256 must identify the reviewed specimen')
        if base is not None:
            board = (base / trial['board']).resolve()
            if not board.is_relative_to(base.resolve()) or board.suffix.lower() not in ('.png', '.jpg', '.jpeg') or not board.is_file():
                raise ValueError(f'{field}.board must be a saved local specimen beside the plan')
            if sha256(board.read_bytes()).hexdigest() != fingerprint:
                raise ValueError(f'{field}.board changed after the font trial')
        candidates = trial.get('candidates', [] if direct_artwork else None)
        minimum = 2 if mode == 'compared' else 0 if direct_artwork else 1
        if not isinstance(candidates, list) or len(candidates) < minimum:
            raise ValueError(f'{field} needs actual candidate results')
        sources = set()
        acquired_families = set()
        tested_files = set()
        families = set()
        for candidate in candidates:
            candidate = mapping(candidate, field + '.candidate')
            for key in ('family', 'source', 'observation'):
                require_text(candidate.get(key), f'{field}.candidate.{key}')
            family = candidate['family'].strip().casefold()
            if family in families:
                raise ValueError(f'{field} repeats a candidate family')
            families.add(family)
            link = urlsplit(candidate['source'])
            if link.scheme in ('https', 'http') and link.hostname:
                sources.add(family)
            if 'file' in candidate or 'installed_file' in candidate:
                require_text(candidate.get('license'), f'{field}.candidate.license')
                require_text(candidate.get('file', candidate.get('installed_file')), f'{field}.candidate font file')
                if not re.fullmatch(r'[0-9a-f]{64}', str(candidate.get('sha256', ''))):
                    raise ValueError(f'{field}: fingerprint the acquired desktop font')
                if base is not None:
                    verify_candidate_file(candidate, base, trial['sample'],
                                          family == trial.get('family', '').strip().casefold())
                tested_files.add(family)
                if family in sources:
                    acquired_families.add(family)
        if mode == 'compared' and not sources:
            raise ValueError(f'{field} needs a candidate researched from a public font source')
        if acquired and mode == 'compared' and not acquired_families:
            raise ValueError(f'{field}: download or reuse an official font file for this comparison; '
                             'record candidate file, sha256, license and source. Use limited for a documented acquisition constraint.')
        if acquired and mode == 'compared' and trial['family'].strip().casefold() not in tested_files:
            raise ValueError(f'{field}: verify the selected family itself on the actual sample; a downloaded alternative is insufficient')
        if mode == 'lettering' and not direct_artwork and not sources:
            require_text(trial.get('search'), f'{field}.search (attempt and result)')
        if mode != 'lettering' and trial['family'].strip().casefold() not in families:
            raise ValueError(f'{field}.family must name the tested winner')
    check_type_direction(plan, trials)
    return trials


def check_svg(root, source_dir, trials, slide, page_review, *, staged=None, slide_plan=None, prefix=''):
    layout = ((slide_plan or {}).get('design') or {}).get('poster_layout') or {}
    text_groups = layout.get('text', [])
    artwork_groups = [group for group in text_groups if group.get('artwork_trial')]
    exceptions = {ref for ref, row in layout.get('artwork_exceptions', {}).items() if row['mode'] == 'editable-text'}
    editable_groups = [group for group in text_groups if exceptions.intersection(group.get('artwork_sources', []))]
    if trials is None:
        if artwork_groups or editable_groups:
            raise ValueError(f'{slide} needs the reviewed lettering trial for each planned artwork or editable display group')
        return
    used = {}
    nodes = {}
    visible_text = set()
    artwork = {}

    def visit(element, role=None, family=None):
        tag = element.tag.rsplit('}', 1)[-1]
        if tag == 'defs':
            return
        if ident := element.get('id'):
            nodes[ident] = element
        role = element.get(TRIAL, role)
        inline = re.search(r'(?:^|;)\s*font-family\s*:\s*([^;]+)', element.get('style', ''))
        family = inline[1] if inline else element.get('font-family', family)
        text = ' '.join(''.join(element.itertext()).split()) if tag in ('text', 'tspan') else ''
        if text:
            visible_text.add(element)
            trial = trials.get(role, {})
            actual = (family or '').split(',')[0].strip().strip("'\"").casefold()
            if trial.get('mode') == 'lettering' or not actual or actual != trial.get('family', '').strip().casefold():
                raise ValueError(f'{slide} text {element.get("id") or tag} must use the tested family via {TRIAL}')
            used.setdefault(role, set()).add(text)
        if tag == 'image' and element.get(TRIAL) is not None:
            trial = trials.get(role, {})
            if trial.get('mode') != 'lettering' or element.get('aria-label') != trial['sample']:
                raise ValueError(f'{slide} lettering image needs its artwork trial and exact aria-label')
            used.setdefault(role, set()).add(' '.join(trial['sample'].split()))
            artwork[element] = role
            href = element.get('href') or element.get(XLINK, '')
            path = (source_dir / href).resolve()
            data = (staged or {}).get(path)
            if path.suffix.lower() != '.png' or (data is None and not path.is_file()):
                raise ValueError(f'{slide} lettering needs a local transparent PNG')
            from PIL import Image
            with Image.open(BytesIO(data) if data is not None else path) as image:
                alpha = image.convert('RGBA').getchannel('A').getextrema()
                if image.format != 'PNG' or alpha[0] == 255 or alpha[1] == 0:
                    raise ValueError(f'{slide} lettering PNG needs both visible ink and transparency')
        for child in element:
            visit(child, role, family)

    visit(root)
    for group in artwork_groups:
        ident = group['id']
        role = group['artwork_trial']
        holder = nodes.get(prefix + ident)
        descendants = set(holder.iter()) if holder is not None else set()
        images = descendants.intersection(artwork)
        if len(images) != 1 or any(artwork[node] != role for node in images) or descendants & visible_text:
            raise ValueError(f'{slide} text group {ident} must use its approved independent lettering PNG via {TRIAL}')
        expected = ''.join(slide_plan['content'][index - 1] for index in group['copy'])
        if ''.join(trials[role]['sample'].split()) != ''.join(expected.split()):
            raise ValueError(f'{slide} lettering PNG for {ident} must contain the exact planned words')
    for group in editable_groups:
        holder = nodes.get(prefix + group['id'])
        descendants = set(holder.iter()) if holder is not None else set()
        if not descendants & visible_text or descendants.intersection(artwork):
            raise ValueError(f"{slide} text group {group['id']} must use editable text as explicitly requested")
    reviews = mapping(page_review, f'{slide}.font_review')
    if set(reviews) != set(used):
        raise ValueError(f'{slide} needs a fresh font review for each type role actually used on this page')
    for role, actual_texts in used.items():
        field = f'{slide}.font_review.{role}'
        review = mapping(reviews[role], field)
        if review.get('decision') not in ('choose', 'retain'):
            raise ValueError(f'{field}.decision must be choose or retain')
        require_text(review.get('observation'), f'{field}.observation')
        require_text(review.get('sample'), f'{field}.sample')
        sample = ' '.join(review['sample'].split())
        if not any(sample in text for text in actual_texts):
            raise ValueError(f'{field}.sample must be actual text using this role on this page')

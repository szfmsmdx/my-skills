"""Bind reference-led font choices to the anonymous and native specimens actually reviewed."""
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from production_policy import independent_reviewer
from project_state import digest
from reference_fidelity import reference_file, require_region, unique_object
from visual_system import mapping, require_text


RASTER = {'.png', '.jpg', '.jpeg', '.webp'}
PROTOCOL = 'reference-font-screening-v1'
LETTERING = re.compile(r'字体|字形|笔画|笔势|收笔|题字|题签|手书|书法|字重|字号|字距|字面|笔迹|typogra|typeface|lettering|letterform|font|glyph|stroke', re.I)
NON_TYPE = re.compile(r'配色|蓝灰|颜色|色彩|底色|背景|构图|材质|纹理|布局|构图|照片|插画|图像|palette|colou?r|layout|composition|background|image|photo|texture|illustrat', re.I)


def normalized(value):
    return ' '.join(value.split()).casefold()


def role_slides(plan, role):
    slides = plan.get('slides', [])
    bound = [slide for slide in slides if role in (slide.get('font_review') or {})]
    return bound or [slide for slide in slides if not slide.get('font_review')]


def type_reference(use, role, reference):
    if use.get('mode') not in ('direct', 'adapt'):
        return False
    if use.get('scope') != 'accent' and 'font_roles' not in use:
        return True
    basis = use.get('scope_basis', '')
    require_text(basis, 'reference_use.scope_basis')
    # An isolated lettering accent and an isolated colour are both legitimate references.
    # For ambiguous/multilingual prose the author can name the actual role(s) in the same scope.
    clauses = re.split(r'[。；;.!?！？]|\bbut\b|但(?:是)?', basis, flags=re.I)
    positive = [re.split(r'不(?:取|借|用|含|采|包|参|复)|未(?:取|借|用|含)|排除|不涉及|无关|无需|\b(?:not|no|without|except|excluding)\b', clause, maxsplit=1, flags=re.I)[0] for clause in clauses]
    if 'font_roles' in use:
        roles = use['font_roles']
        if isinstance(roles, dict):
            if roles.keys() != set(use['pages']):
                raise ValueError('reference_use.font_roles must identify the scope of each reference on this mixed-source page')
            roles = roles[reference]
        if not isinstance(roles, list) or any(not isinstance(r, str) or not r.strip() for r in roles):
            raise ValueError('reference_use.font_roles must list the roles actually borrowed in this accent')
        uses_type = any(LETTERING.search(part) for part in positive)
        if not isinstance(use['font_roles'], dict) and ((role in roles and not uses_type and NON_TYPE.search(basis)) or
                (not roles and uses_type and re.search(r'(?:借|沿用|复用)(?:原页的?)?(?:题字|字形|字体|笔画)|borrow(?:s|ed)?\s+(?:the\s+)?(?:lettering|typography|glyphs?)', basis, re.I))):
            raise ValueError('reference_use.font_roles conflicts with its stated lettering scope')
        return role in roles
    if any(LETTERING.search(part) for part in positive):
        return True
    if NON_TYPE.search(basis) or LETTERING.search(basis):
        return False
    raise ValueError('Identify which lettering roles the isolated accent borrows in reference_use.font_roles (an empty list is valid for a non-type accent)')


def role_references(plan, role):
    refs = set()
    for slide in role_slides(plan, role):
        use = slide.get('reference_use') or {}
        refs.update(ref for ref in use.get('pages', []) if type_reference(use, role, ref))
    return refs


class SpecimenHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []
        self.words = []
        self.hidden = 0
        self.svg = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('style', 'script', 'head'):
            self.hidden += 1
        if tag == 'img' and attrs.get('src'):
            self.images.append(attrs['src'])
        if tag == 'svg':
            self.svg = True

    def handle_endtag(self, tag):
        if tag in ('style', 'script', 'head'):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.words.append(data.strip())


class Evidence:
    def __init__(self, base):
        self.base = Path(base)
        self.files = {}

    def read(self, name, field):
        if isinstance(name, str) and urlsplit(name).scheme:
            raise ValueError(f'{field} needs a local project-relative file')
        path = reference_file(self.base, name, field)
        try:
            data = path.read_bytes()
        except OSError as error:
            raise ValueError(f'{field}: missing or unreadable evidence {name}') from error
        self.files[path.relative_to(self.base.resolve()).as_posix()] = sha256(data).hexdigest()
        return path, data

    def json(self, name, field):
        _, data = self.read(name, field)
        try:
            report = json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique_object)
        except (UnicodeError, json.JSONDecodeError) as error:
            raise ValueError(f'{field} needs a readable JSON review receipt') from error
        return report, sha256(data).hexdigest()

    def receipt(self, name, field):
        report, fingerprint = self.json(name, field)
        return mapping(report, field), fingerprint

    def attest(self, row, key, observed, field):
        if key in row and row[key] != observed:
            raise ValueError(f'{field}: the receipt differs from the independently supplied SHA-256')
        if key + '_file' in row:
            _, raw = self.read(row[key + '_file'], field + '.digest')
            try:
                digest_line = raw.decode('utf-8-sig').strip().split()
            except UnicodeError as error:
                raise ValueError(f'{field}: unreadable detached SHA-256') from error
            if not digest_line or digest_line[0] != observed:
                raise ValueError(f'{field}: detached SHA-256 does not match the original receipt bytes')

    def board(self, name, sample, field, *, blind_names=()):
        path, data = self.read(name, field)
        suffix = path.suffix.lower()
        if suffix in RASTER:
            crop_signature(data, None, field)
        elif suffix in ('.svg', '.pdf'):
            vector_ink(data, suffix, field)
        elif suffix in ('.html', '.htm'):
            try:
                markup = data.decode('utf-8-sig')
            except UnicodeError as error:
                raise ValueError(f'{field} needs a UTF-8 specimen') from error
            document = SpecimenHTML()
            document.feed(markup)
            visible = ''.join(document.words)
            if {normalized(word) for word in document.words}.intersection(blind_names):
                raise ValueError(f'{field} visibly reveals a candidate family on the anonymous board')
            local = False
            for location in document.images:
                url = urlsplit(location)
                if url.scheme == 'data' and location.startswith('data:image/') and ',' in location:
                    from base64 import b64decode
                    if ';base64,' in location:
                        try:
                            payload = b64decode(location.split(',', 1)[1], validate=True)
                            if location.startswith('data:image/svg+xml'):
                                vector_ink(payload, '.svg', field)
                            else:
                                crop_signature(payload, None, field)
                        except (ValueError, OSError) as error:
                            raise ValueError(f'{field} has an unreadable embedded specimen') from error
                        local = True
                elif not url.scheme and not url.netloc and url.path:
                    image_name = (path.parent.relative_to(self.base.resolve()) / unquote(url.path)).as_posix()
                    asset, image = self.read(image_name, field + '.image')
                    if asset.suffix.lower() == '.svg':
                        vector_ink(image, '.svg', field)
                    else:
                        crop_signature(image, None, field)
                    local = True
            has_sample = ''.join(sample.split()) in ''.join(visible.split())
            inline = document.svg and (has_sample or re.search(r'<(?:path|image|use|polygon)\b', markup, re.I))
            if not local and not (inline or (has_sample and 'font-family' in markup.casefold())):
                raise ValueError(f'{field} needs actual inspectable specimens, such as local images or the sample set in the candidate faces')
        else:
            raise ValueError(f'{field} needs a local HTML, SVG, PDF or image specimen board')
        return sha256(data).hexdigest()


def vector_ink(data, suffix, field):
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    try:
        with pymupdf.open(stream=data, filetype=suffix[1:]) as doc:
            for page in doc:
                extent = max(page.rect.width, page.rect.height)
                if extent <= 0:
                    continue
                scale = min(1, 384 / extent)
                pixels = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY).samples
                if pixels and min(pixels) != max(pixels):
                    return
    except (RuntimeError, ValueError) as error:
        raise ValueError(f'{field} is not a readable {suffix} board') from error
    raise ValueError(f'{field} contains a blank {suffix} board')


def crop_signature(data, area, field):
    from PIL import Image, ImageChops
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format not in ('PNG', 'JPEG', 'WEBP'):
                raise ValueError(f'{field} needs a raster screen image')
            if area is None:
                image = source.copy()
            else:
                require_region(area, field + '.region')
                x, y, w, h = area
                image = source.crop((round(x*source.width), round(y*source.height), round((x+w)*source.width), round((y+h)*source.height)))
            if min(image.size) < 2:
                raise ValueError(f'{field} has no visible specimen area')
            # Downsample locally for a cheap blank/duplicate check. It is the reader who judges the glyphs.
            image.thumbnail((256, 256))
            ink = image.convert('RGBA')
            paper = Image.new('RGBA', ink.size, 'white')
            paper.alpha_composite(ink)
            rgb = paper.convert('RGB')
            if not ImageChops.difference(rgb, Image.new('RGB', rgb.size, rgb.getpixel((0, 0)))).getbbox():
                raise ValueError(f'{field} contains a blank specimen area')
            return (rgb.size, sha256(rgb.tobytes()).hexdigest())
    except OSError as error:
        raise ValueError(f'{field} is not a readable specimen image') from error


def choice_list(values, pool, field):
    if (not isinstance(values, list) or not values or any(not isinstance(value, str) or value not in pool for value in values)
            or len(set(values)) != len(values)):
        raise ValueError(f'{field} must name distinct anonymous IDs from this specimen pool')
    return set(values)


def qualitative_tradeoff(value, codes, field):
    require_text(value, field)
    if not re.search(r'合计|总分|加总|加权|最高分|\b(?:sum|total|weighted|combined score)\b|\d\s*\+\s*\d', value, re.I):
        return
    # Reject a bare arithmetic verdict. A reader may mention a total alongside a concrete visual judgment.
    remaining = re.sub(r'\b(?:because|has|the|highest|best|of|combined|sum|total|scores?|weighted|wins?|choose|chose|selected|is|points?|and|equals?)\b|所以|因为|因此|综合|分数|最高|更高|合计|总分|加权|加总|获胜|胜出|入选|选择|选|分|的', '', value, flags=re.I)
    for ident in sorted(codes,key=len,reverse=True):
        remaining = remaining.replace(ident, '')
    if not re.search(r'[^\W\d_]', remaining, re.UNICODE):
        raise ValueError(f'{field}: explain the visual tradeoff on this page instead of picking the highest total')


def check_discovery(review, trial, key, files, field):
    rows = trial.get('candidates', [])
    if 'discovery' in review:
        catalogue, _ = files.json(review['discovery'], field + '.discovery')
        rows = catalogue.get('candidates', catalogue.get('faces', catalogue)) if isinstance(catalogue, dict) else catalogue
        if isinstance(rows, dict):
            rows = [dict(mapping(value, field + '.discovery candidate'), id=ident) for ident, value in rows.items()]
    if not isinstance(rows, list):
        raise ValueError(f'{field}: use traceable candidate samples in the discovery catalogue')
    seen = set()
    for item in rows:
        row = mapping(item, field + '.discovery candidate')
        family, source = row.get('family'), row.get('source')
        if not isinstance(family, str) or not isinstance(source, str):
            continue
        if normalized(source) in ('', 'local', 'installed', 'system', '本地', '系统'):
            location = row.get('file') or row.get('installed_file')
            if not row.get('license') or not isinstance(location, str):
                continue
            local = Path(location)
            if not local.is_absolute():
                local = files.base / local
            if local.suffix.lower() not in ('.ttf', '.otf', '.ttc', '.otc') or not local.is_file():
                continue
        if 'id' in row and row['id'] in key and normalized(key[row['id']]) != normalized(family):
            raise ValueError(f'{field}: discovery and anonymous key identify different faces for {row["id"]}')
        seen.add(normalized(family))
    if missing := {normalized(family) for family in key.values()} - seen:
        raise ValueError(f'{field}: trace each anonymous specimen to a family and actual library/source in candidates or discovery; missing {", ".join(sorted(missing))}')


def desktop_face(candidate, base):
    if 'installed_file' in candidate:
        require_text(candidate['installed_file'], 'installed font path')
        path = Path(candidate['installed_file'])
        if not path.is_absolute() or 'file' in candidate:
            raise ValueError('Use one installed font path or one project-relative font file')
    else:
        path = reference_file(base, candidate.get('file'), 'candidate font file')
    if path.suffix.lower() not in ('.otf', '.ttf', '.ttc', '.otc'):
        raise ValueError('Use a downloadable desktop font for the specimen')
    index = candidate.get('face_index', 0)
    if type(index) is not int or index < 0:
        raise ValueError('Font collection face_index must be a nonnegative integer')
    return path.resolve(), index


def office_face(path, index):
    import uharfbuzz as hb
    face = hb.Face(hb.Blob.from_file_path(str(path)), index)
    os2 = face.reference_table('OS/2').data
    if len(os2) < 6:
        return set(), None, None
    families = {normalized(name) for key in (1,16,21) if (name := face.get_name(key))}
    style = normalized(face.get_name(17) or face.get_name(2) or face.get_name(22) or '')
    if style in ('normal','roman','regular'):
        style = 'regular'
    # OS/2.usWeightClass can be identical for distinctly named Bold and Regular files.
    # Include the italic/bold/oblique selection bits and the Mac bold/italic style bits.
    selection = int.from_bytes(os2[62:64], 'big') & 0x221
    mac_style = int.from_bytes(face.reference_table('head').data[44:46], 'big') & 3
    return families, int.from_bytes(os2[4:6], 'big'), (style, selection, mac_style)


def require_face_check(label, sample, candidate, view, files):
    field = label + '.face_check'
    proof = mapping(view.get('face_check'), field + ' (compare these same-family, same-weight faces on the actual native screen)')
    if proof.get('verdict') != 'match':
        raise ValueError(f'{field}: native scoring needs a matched face; correct or resolve the reported wrong/unverified face')
    require_text(proof.get('sample'), field + '.sample')
    if ''.join(proof['sample'].split()) not in ''.join(sample.split()):
        raise ValueError(f'{field}.sample must quote the actual native trial words inspected in the comparison')
    require_text(proof.get('observation'), field + '.observation (the distinguishing strokes the native reader checked)')
    expected = view.get('screen_sha256')
    if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
        raise ValueError(f'{field}: bind the face comparison to the current screen_sha256')
    previous = proof.get('previous_screen_sha256')
    if previous is not None and (not isinstance(previous, str) or not re.fullmatch('[0-9a-f]{64}', previous) or previous == expected):
        raise ValueError(f'{field}: the corrected native screenshot must replace the previously reported incorrect render')
    path, index = desktop_face(candidate, files.base)
    if (proof.get('font_sha256') != candidate.get('sha256') or not path.is_file() or
            type(proof.get('face_index', 0)) is not int or proof.get('face_index', 0) != index):
        raise ValueError(f'{field}: identify the tested desktop font bytes and collection face')
    from reference_fidelity import checked_bytes
    checked_bytes(path, proof.get('font_sha256'), field + '.font_sha256')
    if 'region' in proof:
        require_region(proof['region'], field + '.region')
    board = files.board(proof.get('board'), proof['sample'], field + '.board')
    if board != proof.get('board_sha256') or board == expected or board in files.pre_native_boards:
        raise ValueError(f'{field}: bind a separate comparison of the intended file and native glyphs to its actual board_sha256')


def verify_scored_faces(scored):
    cache, groups, named = {}, {}, {}
    required = set()
    for n, (_, _, candidate, view, files) in enumerate(scored):
        if 'face_check' in view:
            required.add(n)
        if not ('file' in candidate or 'installed_file' in candidate):
            continue
        path, index = desktop_face(candidate, files.base)
        declared = (candidate.get('sha256'), index)
        named.setdefault(normalized(candidate['family']), []).append((declared, path))
        if not path.is_file():
            continue
        if (path, index) not in cache:
            cache[path, index] = office_face(path, index)
        families, weight, style = cache[path, index]
        for family in families:
            groups.setdefault((family, weight), []).append((n, style))
    for rows in named.values():
        if len({ident for ident, _ in rows}) > 1 and any(not path.is_file() for _, path in rows):
            raise ValueError('Different scored files share a family: supply the actual desktop faces to check the native font mapping')
    for rows in groups.values():
        if len({style for _, style in rows}) > 1:
            required.update(n for n, _ in rows)
    missing = [scored[n][0] for n in sorted(required) if 'face_check' not in scored[n][3]]
    if missing:
        raise ValueError('Native same-family, same-weight files with different face styles need a separate face_check for: ' + ', '.join(missing))
    for n in sorted(required):
        require_face_check(*scored[n])


def review_screening(plan, role, trial, refs, files, stage, scored):
    field = f'font_trials.{role}.screening'
    review = mapping(trial.get('screening'), field)
    reference, sample = review.get('reference'), review.get('reference_text')
    if not isinstance(reference, str) or reference not in refs:
        raise ValueError(f'{field}.reference must identify an actual lettering reference for this role')
    require_text(sample, field + '.reference_text')
    files.pre_native_boards = {files.board(review.get('overview'), sample, field + '.overview')}
    if review.get('reference_crop'):
        files.pre_native_boards.add(files.board(review['reference_crop'], sample, field + '.reference_crop'))
    frozen, frozen_hash = files.receipt(review.get('frozen_shortlist'), field + '.frozen_shortlist')
    key = mapping(review.get('key', frozen.get('key')), field + '.key')
    if not key or ('key' in frozen and frozen['key'] != key):
        raise ValueError(f'{field}: preserve the anonymous family key used when the author froze the shortlist')
    for ident, family in key.items():
        require_text(ident, field + '.key ID')
        require_text(family, field + '.key family')
    families = {normalized(family) for family in key.values()}
    if len(families) != len(key) or families.intersection(normalized(ident) for ident in key):
        raise ValueError(f'{field}.key must map distinct anonymous IDs to distinct candidate faces')
    check_discovery(review, trial, key, files, field)
    shortlisted = choice_list(frozen.get('shortlist'), key, field + '.frozen_shortlist.shortlist')
    board_hash = files.board(review.get('blind_board'), sample, field + '.blind_board', blind_names=families)
    files.pre_native_boards.add(board_hash)
    blind, blind_hash = files.receipt(review.get('blind_receipt'), field + '.blind_receipt')
    files.attest(review, 'blind_receipt_sha256', blind_hash, field + '.blind_receipt')
    author = (plan.get('content_intake') or {}).get('author')
    if not independent_reviewer(blind.get('reviewer'), author):
        raise ValueError(f'{field}: the blind reader must be independent of the author')
    if blind.get('board_sha256') != board_hash or blind.get('shortlist_sha256') != frozen_hash:
        raise ValueError(f'{field}: bind the blind receipt to the actual anonymous board and the unopened frozen shortlist digest')
    if 'reference_text' in blind and ''.join(str(blind['reference_text']).split()) != ''.join(sample.split()):
        raise ValueError(f'{field}: the blind reader used different reference words')
    if not review.get('reference_crop') and 'reference_text' not in blind:
        raise ValueError(f'{field}: point to the original crop or have the blind reader identify the original words on the joint board')
    if any(name in blind for name in ('shortlist', 'key', 'challenger', 'winner', 'family')):
        raise ValueError(f'{field}: preserve the pre-reveal blind receipt without the author shortlist, family names or final decision')
    require_text(blind.get('observation'), field + '.blind_receipt.observation')
    if blind.get('verdict') == 'reopen' and not blind.get('picks'):
        raise ValueError(f'{field}: reopen the search; the blind reader found no suitable candidate')
    choice_list(blind.get('picks'), key, field + '.blind_receipt.picks')
    challenger = review.get('challenger')
    eliminated = key.keys() - shortlisted
    require_text(review.get('challenge_reason'), field + '.challenge_reason')
    if eliminated and (not isinstance(challenger, str) or challenger not in eliminated):
        raise ValueError(f'{field}: challenge an actual elimination from the frozen author shortlist')
    if not eliminated and challenger is not None:
        raise ValueError(f'{field}: every eligible candidate is already in the shortlist')
    direction = review.get('direction', reference)
    require_text(direction, field + '.direction')
    roster = frozenset(normalized(key[ident]) for ident in shortlisted)
    previous = review.get('prior_shortlists', [])
    if not isinstance(previous, list):
        raise ValueError(f'{field}.prior_shortlists needs a list of known previous directions and local shortlist files')
    repeated = False
    for item in previous:
        prior = mapping(item, field + '.prior_shortlists')
        require_text(prior.get('direction'), field + '.prior_shortlists.direction')
        archive, _ = files.receipt(prior.get('file'), field + '.prior_shortlists.file')
        previous_key = mapping(archive.get('key', archive), field + '.prior_shortlists.key')
        ids = choice_list(archive.get('shortlist', list(previous_key)), previous_key, field + '.prior_shortlists.shortlist')
        for ident in ids:
            require_text(previous_key[ident], field + '.prior_shortlists.family')
        earlier = frozenset(normalized(previous_key[ident]) for ident in ids)
        repeated |= normalized(prior['direction']) != normalized(direction) and earlier == roster
    files.blind_digest = digest(files.files)
    if stage == 'blind':
        # This is the normal bootstrap path: a candidate PPTX must exist before its native receipt can.
        return roster, (reference, direction), None
    native = mapping(review.get('native'), field + '.native')
    if not isinstance(native.get('app'), str) or not re.search(r'(?<![a-z])(?:powerpoint|wps|keynote|impress)(?![a-z])', native['app'], re.I):
        raise ValueError(f'{field}.native.app must identify the native application that displayed these pages')
    report, native_hash = files.receipt(native.get('receipt'), field + '.native.receipt')
    files.attest(native, 'receipt_sha256', native_hash, field + '.native.receipt')
    if not independent_reviewer(report.get('reviewer'), author):
        raise ValueError(f'{field}: the native scores must come from a reader independent of the author')
    if repeated:
        require_text(report.get('reuse_review'), field + '.native.reuse_review (why this previous shortlist also fits the new direction)')
    if 'blind_sha256' in report and report['blind_sha256'] != blind_hash:
        raise ValueError(f'{field}: native reviewer used another blind receipt')
    if not eliminated:
        require_text(report.get('no_challenger_reason'), field + '.native.no_challenger_reason (why the search exhausted the eligible pool)')
    views = mapping(report.get('views'), field + '.native.views')
    if (views.keys() - key.keys() or not shortlisted.intersection(views) or (challenger is not None and challenger not in views)
            or (len(views) < 2 and (len(key) != 1 or trial.get('mode') != 'limited'))):
        raise ValueError(f'{field}: the native comparison must display an author finalist and the eligible challenger (or the eligible finalists when all advanced)')
    if 'previous_receipt' in native:
        previous, _ = files.receipt(native['previous_receipt'], field + '.native.previous_receipt')
        old_views = mapping(previous.get('views'), field + '.native.previous_receipt.views')
        for ident in views.keys() & old_views.keys():
            old = mapping(old_views[ident], field + '.native.previous_receipt.' + ident)
            issue = (old.get('face_check') or {}).get('verdict')
            if issue in ('wrong-face', 'unverified'):
                current = mapping(views[ident], field + '.native.views.' + ident)
                if (current.get('face_check') or {}).get('verdict') != 'match':
                    raise ValueError(f'{field}.{ident}: resolve the recorded face issue before scoring this native contestant')
                if issue == 'wrong-face' and (not old.get('screen_sha256') or old['screen_sha256'] == current.get('screen_sha256')):
                    raise ValueError(f'{field}.{ident}: replace the screenshot identified in the prior wrong-face receipt')
    signatures = set()
    screens = {}
    tested = {normalized(c['family']): c for c in trial.get('candidates', []) if isinstance(c, dict) and isinstance(c.get('family'), str)}
    for ident, value in views.items():
        view = mapping(value, field + '.native.views.' + ident)
        if normalized(key[ident]) not in tested:
            raise ValueError(f'{field}: register the native contestant {key[ident]} in the trial candidates')
        label = field + '.native.views.' + ident
        if 'face_check' in view and mapping(view['face_check'], label + '.face_check').get('verdict') != 'match':
            raise ValueError(f'{label}: the wrong or unverified native face cannot receive scores')
        path, data = files.read(view.get('screen'), field + '.native.screen')
        screen_hash = sha256(data).hexdigest()
        if path.suffix.lower() not in RASTER or screen_hash == board_hash:
            raise ValueError(f'{field}: use a native slide image for each contestant')
        if 'screen_sha256' in view and view['screen_sha256'] != screen_hash:
            raise ValueError(f'{field}: native screenshot changed after independent review')
        if screen_hash in screens and (not screens[screen_hash] or not view.get('region')):
            raise ValueError(f'{field}: identical screen pixels need an explicit region for each contestant on a shared board')
        screens[screen_hash] = view.get('region')
        sig = crop_signature(data, view.get('region'), field + '.native.screen')
        if sig in signatures:
            raise ValueError(f'{field}: distinct contestants point to identical screen pixels; locate each on the actual native page')
        signatures.add(sig)
        for axis in ('similarity', 'fit'):
            score = view.get(axis)
            if type(score) not in (int, float) or not isfinite(score) or not 0 <= score <= 5:
                raise ValueError(f'{field}: score {ident}.{axis} independently from 0 to 5 on the native page')
            require_text(view.get(axis + '_reason'), field + '.native.' + ident + '.' + axis + '_reason')
        if normalized(view['similarity_reason']) == normalized(view['fit_reason']):
            raise ValueError(f'{field}: explain original-lettering similarity and new-page fit separately')
        scored.append((label, trial.get('sample', ''), tested[normalized(key[ident])], view, files))
    winner = report.get('winner')
    qualitative_tradeoff(report.get('tradeoff'), key, field + '.native.tradeoff')
    if any(k in review and review[k] != report.get(k) for k in ('winner', 'tradeoff')):
        raise ValueError(f'{field}: the recorded decision differs from the independent native receipt')
    if 'views' in native and native['views'] != views:
        raise ValueError(f'{field}: the inline scores differ from the independent native receipt')
    if winner == 'reopen':
        raise ValueError(f'{field}: reopen the search; the native reader returned this round')
    if not isinstance(winner, str) or winner not in views or normalized(key[winner]) != normalized(trial.get('family') or ''):
        raise ValueError(f'{field}: the native winner must be a tested contestant and the family actually selected')
    return roster, (reference, direction), report


def check_screenings(plan, trials, base, *, stage, evidence=None, only=None):
    if stage not in ('blind', 'native', None):
        raise ValueError('Use blind before native rendering and native for expansion and delivery')
    history = {}
    scored, checked = [], {}
    selections = (plan.get('reference_selection') or {}).get('user_references') or []
    old = (plan.get('brief') or {}).get('input_mode') == 'existing_deck'
    active = {role for slide in plan.get('slides', []) for role in (slide.get('font_review') or {})}
    for role, trial in trials.items():
        if (only is not None and role not in only) or (active and role not in active):
            continue
        trial = mapping(trial, f'font_trials.{role}')
        if 'screening' not in trial and (not stage or old or trial.get('mode') != 'compared'):
            continue
        refs = role_references(plan, role)
        if selections and 'screening' not in trial:
            refs.intersection_update(selections)
        if not refs and 'screening' not in trial:
            continue
        if 'screening' not in trial:
            raise ValueError(f'font_trials.{role}: reference-led open choice needs screening with the real overview, blind review and native comparison')
        if base is None:
            if stage:
                raise ValueError(f'font_trials.{role}: supply the authoring plan directory to verify the reviewed evidence')
            continue
        files = Evidence(base)
        roster, direction, report = review_screening(plan, role, trial, refs, files, stage or 'blind', scored)
        if report and roster in history and any(other != direction for other in history[roster]):
            require_text(report.get('reuse_review'), f'font_trials.{role}: this shortlist recurs across different directions; record the independent reuse_review on these actual specimens')
        history.setdefault(roster, set()).add(direction)
        checked[role] = files
    verify_scored_faces(scored)
    if evidence is not None:
        evidence.update({role: {'blind': files.blind_digest, 'reviewed': digest(files.files)} for role, files in checked.items()})


def check_frozen_boards(plan, build, evidence):
    active = {role for slide in plan.get('slides', []) for role in (slide.get('font_review') or {})}
    for role, expected in build.get('font_screening_inputs', {}).items():
        if (not active or role in active) and evidence.get(role, {}).get('blind') != expected:
            raise ValueError(f'font_trials.{role}: the specimen, frozen shortlist or blind receipt changed since this candidate deck was built')

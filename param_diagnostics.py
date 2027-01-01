"""Profile-driven parameter requests and evidence checks. No UI access."""
from decimal import Decimal
import re

LABEL = re.compile(r'[A-Za-z][A-Za-z0-9_.+-]{0,26}')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9 _.,()+#%/\-]{0,119}')
TERM = re.compile(r'(C|R|TOL)=([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d{1,3})?)(MEG|[TGMKkmunpfaUFPNµμ%]?)', re.ASCII)


def shape_profile(profile):
    return profile['kind']=='unsupported' and profile['field']=='SubCkt-(Shape)'


def configure(item, profile, args):
    """Validate before File/New. Never silently substitute another requested value."""
    requested = args.get('value','')
    model = args.get('model','')
    shape = shape_profile(profile)
    unsupported = profile['kind']=='unsupported'
    if 'model' in args:
        if not (shape and item['model'] and model.strip()==model and NAME.fullmatch(model)):
            raise RuntimeError('Expected an exact model name for a SubCkt shape picker')
        if not requested:
            raise RuntimeError('Supply a macro parameter or Label=... when overriding the model')
        item['model']=model
        item['dialog']=item['dialog'].partition(' - ')[0]+' - '+model
    if requested.startswith('Label='):
        if not unsupported or not LABEL.fullmatch(requested[6:]):
            raise RuntimeError('Label=... requires one unmapped icon and a valid reference')
        mode='label_only'
    elif unsupported and requested:
        if not shape or not TERM.fullmatch(requested):
            raise RuntimeError('Use Label=... or a supported macro first term such as R=2K')
        mode='macro_first_term'
    elif unsupported:
        mode='inspect_and_label'
    else:
        mode='profile'
    return dict(mode=mode, electrical_candidate=mode in ('macro_first_term','profile'),
                requires_shape=profile['expected'] if shape else '',
                exact_model=item['model'], live_verified=False)


def replace_first(before,requested):
    """Retain suffix, engineering notation, remaining fields and whitespace."""
    if not before or len(before)>240 or not before.isprintable():
        return ''
    old,space,tail=before.partition(' ')
    a,b=TERM.fullmatch(old),TERM.fullmatch(requested)
    if not a or not b or a[1]!=b[1] or a[3]!=b[3] or Decimal(a[2])==Decimal(b[2]):
        return ''
    if space and (not tail.split() or not all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*=[A-Za-z0-9.+%µμ-]+', t) for t in tail.split())):
        return ''
    if any(token.partition('=')[0]==a[1] for token in tail.split()):
        return ''
    return requested+space+tail


def identity(record,title):
    model = record.get('expected_model')
    if not model:return True
    ref,sep,device=title.partition(' - ')
    return bool(LABEL.fullmatch(ref) and sep and device==model
                and record.get('model')==model and record.get('selection')=='row confirmed'
                and record.get('hint_verified') and str(record.get('picker','')).startswith('TMacroPicker '))


def verification_error(rec):
    """Validate the new evidence when present, preserving old test semantics."""
    if rec.get('expected_model'):
        if not all(identity(rec,rec.get(k,'') or '') for k in ('dialog','after_title','reopen_title')):
            return 'model_identity_mismatch'
        expected=rec.get('expected_shape')
        if not expected or any(rec.get(k)!=expected for k in ('shape','after_shape','reopen_shape')):
            return 'shape_mismatch'
        if rec.get('kind')=='text':
            target=rec.get('target','')
            if not target or replace_first(rec.get('before',''),target.partition(' ')[0])!=target:
                return 'unverified_macro_change'
    if rec.get('kind')=='label' and rec.get('request_mode'):
        for field,stage in [('before','dialog'),('after','after_title'),('reopened','reopen_title')]:
            if not rec.get(field) or (rec.get(stage) or '').partition(' - ')[0]!=rec[field]:
                return 'label_title_mismatch'
    return ''


def diagnosis(record):
    if record.get('icon_id')=='00-00' and record.get('reopen_title')==' - Ground' and not record.get('reopened'):
        return 'ground_reopen_title_blank'
    if record.get('read_error'):
        return record['read_error']
    if record.get('status') in ('label_only','passed'):
        issue=verification_error(record)
        if issue:return issue
    if record.get('kind')=='label':
        return 'label_only' if record.get('status')=='label_only' else 'label_unverified'
    return ''

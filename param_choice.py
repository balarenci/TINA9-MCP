"""Select one exact property option on a caller-guarded disposable page.

No confirmation, keyboard shortcuts, model browsers or ellipsis buttons.
"""
import ctypes as c
import ctypes.wintypes as wt
import json
import lab as L
import parts
import winui as ui

u = ui.u
_LISTS = {'listbox', 'tlistbox', 'tpopuplistbox', 'combolbox', 'tdropdownlistbox'}


def _check(h, k):
    L.guard(h)
    a = u.GetParent(k)
    ui.require(ui.process and all(ui.pid(i) == ui.process and ui.visible(i)
                                 and u.IsWindowEnabled(i) for i in (h, k, a)),
               'Property controls changed process or visibility')
    ui.require(ui.caption(h, 1) == 'TSchPropertyEditor'
               and ui.caption(k, 1) == 'TpiMaskEdit'
               and ui.caption(a, 1) == 'TAttributeEditor'
               and u.IsChild(h, a), 'Unexpected property controls')
    return a, L.rect(k), L.rect(a), ui.caption(h)


def _find_arrow(image, origin, edit_box, editor_box):
    # Classic 15 px TINA arrow has black rows 7,5,3,1. Do not match
    # ellipses, check boxes, empty space or unknown themed controls.
    width, height, pixels = image
    x, y, r, b = edit_box
    left, top, right, bottom = editor_box
    if not (11 <= right-r <= 24 and 11 <= bottom-top <= 22
            and left <= x < r and top <= (y+b)//2 < bottom):
        return None
    ox, oy = origin
    def dark(px, py):
        offset = 4*((py-oy)*width + (px-ox))
        return max(pixels[offset:offset+3]) < 64
    for cx in range(max(r+4, right-10, ox+4), min(right-4, ox+width-4)):
        for cy in range(max(top+2, oy, (y+b)//2-4), min(bottom-3, oy+height-3, (y+b)//2+2)):
            if all(dark(cx+i, cy+j) == (abs(i) <= 3-j)
                   for j in range(4) for i in range(-4, 5)):
                return cx, cy+1


def _arrow(h, k, state, out, trace):
    # Capture from the same TINA DC used for the dialog screenshot. A single
    # BitBlt also avoids mixing frames from many individual desktop reads.
    a, edit_box, editor_box, _ = state
    for src, name in ((a, 'choice_row'), (h, 'choice_dialog')):
        ui.require(_check(h, k) == state, 'Property changed before arrow capture')
        origin = wt.POINT()
        ui.require(u.ClientToScreen(src, c.byref(origin)), 'No editor origin')
        image = L.gc.raster(src)
        ui.require(_check(h, k) == state, 'Property changed during arrow capture')
        L.gc.save(out / (name + '.png'), [image])
        xy = origin.x, origin.y
        point = _find_arrow(image, xy, edit_box, editor_box)
        trace[name] = dict(origin=xy, size=image[:2], arrow=point)
        if point:
            return point


def _snapshot(h):
    """Diagnostic classes and geometry only. Never query other processes."""
    L.guard(h)
    data = []
    for z in ui.children(h) + ui.top():
        if not ui.visible(z) or ui.pid(z) != ui.process:
            continue
        owner = u.GetWindow(z, 4)
        if z==h:continue
        data.append(dict(handle=z, cls=ui.caption(z, 1), rect=L.rect(z),
                         parent=u.GetParent(z), owner=owner,
                         enabled=bool(u.IsWindowEnabled(z))))
    return data


def _lists(h, k, opened=()):
    x, y, r, b = L.rect(k)
    candidates = []
    for z in ui.children(h) + ui.top():
        if ui.caption(z, 1).lower() not in _LISTS or not u.IsWindowEnabled(z):
            continue
        owner = u.GetWindow(z, 4)
        if not (ui.pid(z) == ui.process and ui.visible(z)):
            continue
        l, t, right, bottom = L.rect(z)
        linked=u.IsChild(h, z) or owner == h or (owner and u.IsChild(h, owner))
        if not linked:
            # TINA's transient ListBox may be unowned. Only the exact, newly
            # opened popup adjacent to this attribute on its GUI thread qualifies.
            if owner or z not in opened or ui.caption(z,1).lower()!='listbox':continue
            a,tt,rr,bb=L.rect(u.GetParent(k))
            if not (a==l and rr==right and (t==bb or bottom==tt) and
                    u.GetWindowThreadProcessId(h,None)==u.GetWindowThreadProcessId(z,None)):continue
        if min(abs(t-b), abs(bottom-y)) <= 9 and max(l, x) < min(r, right):
            candidates.append(z)
    return candidates


def _text(z, i):
    n = parts.send(z, 0x18a, i)
    ui.require(0 <= n < 4096, 'Invalid list item size')
    buf = c.create_unicode_buffer(4096)
    got = parts.send(z, 0x189, i, buf)
    ui.require(0 <= got <= n, 'Unreadable list item')
    return buf.value


def _options(z):
    style = u.GetWindowLongW(z, -16)
    ui.require(not (style & 0x30 and not style & 0x40), 'Owner-drawn list without strings')
    count = parts.send(z, 0x18b)
    ui.require(0 < count <= 5000, 'Unsupported list size')
    return [_text(z, i) for i in range(count)]


def _point(z, i):
    ui.require(parts.send(z, 0x197, i) >= 0, 'Cannot scroll property choices')
    box = wt.RECT()
    client = wt.RECT()
    ui.require(parts.send(z, 0x198, i, c.byref(box)) >= 0
               and u.GetClientRect(z, c.byref(client)), 'No option geometry')
    p = wt.POINT((box.left + box.right)//2, (box.top + box.bottom)//2)
    ui.require(0 <= p.x < client.right and 0 <= p.y < client.bottom
               and box.bottom > box.top and box.right > box.left
               and u.ClientToScreen(z, c.byref(p)), 'Option not visible')
    return p.x, p.y


def choose(h, k, current, target, out):
    """Return (exact in-dialog readback, reason). Caller controls OK/Cancel."""
    trace = dict(current=current, target=target)
    def log(stage):
        trace['stage'] = stage
        (out / 'choice_trace.json').write_text(
            json.dumps(trace, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        state = _check(h, k)
        def verify():
            ui.require(_check(h, k) == state, 'Property row changed')
            ui.require(L.read_edit(k) == current, 'Initial property mismatch')

        ui.require(isinstance(target, str) and target.strip() and target != current,
                   'Expected a distinct nonempty target')
        verify()
        opened=set()
        choices = _lists(h, k)
        trace.update(dialog=h, edit=k, state=state, before=_snapshot(h), lists=choices)
        log('initial')
        if not choices:
            point = _arrow(h, k, state, out, trace)
            ui.require(point, 'No verified drop-down arrow on property row')
            log('arrow_verified')
            verify()
            L.click(h, state[0], *point)
            trace['after_arrow'] = _snapshot(h)
            old_windows={x['handle'] for x in trace['before']}
            for record in trace['after_arrow']:
                z=record['handle']
                if z in old_windows or z==h or ui.pid(z)!=ui.process:continue
                a,b,cx,cy=L.rect(z)
                if not (15<=cx-a<600 and 8<=cy-b<480):continue
                trace.setdefault('popup',[]).append((z,[(q,ui.caption(q,1),L.rect(q)) for q in ui.children(z)]))
                if 'list' in ui.caption(z,1).lower() or ui.caption(z,1)=='#32768':
                    L.crop(z,0,0,cx-a,cy-b,out/('options_%d.png'%z))
            log('arrow_clicked')
            verify()
            rc = wt.RECT()
            if (u.GetClientRect(h, c.byref(rc)) and 0 < rc.right <= 1200
                    and 0 < rc.bottom <= 800):
                L.crop(h, 0, 0, rc.right, rc.bottom, out / 'choice_open.png')
                verify()
            opened={r['handle'] for r in trace['after_arrow']}-old_windows
            choices = _lists(h, k, opened)
            trace['lists'] = choices
        ui.require(len(choices) == 1, 'No unique standard property list')
        z = choices[0]
        log('list_found')
        names = _options(z)
        (out / 'choices.json').write_text(json.dumps(dict(current=current, target=target,
                    options=names), ensure_ascii=False, indent=2), encoding='utf-8')
        ui.require(names.count(target) == 1 and names.count(current) == 1,
                   'Current or target missing or ambiguous in list')
        i = names.index(target)
        verify()
        ui.require(_lists(h, k, opened) == [z], 'List replaced')
        point = _point(z, i)
        verify()
        ui.require(_lists(h, k, opened) == [z] and _text(z, i) == target, 'Option changed')
        trace.update(index=i, point=point)
        log('target_verified')
        L.click(h, z, *point)
        ui.require(_check(h, k) == state, 'Property row changed after selection')
        trace['readback'] = L.read_edit(k)
        ui.require(trace['readback'] == target, 'Property did not read back exact target')
        ui.require(not _lists(h, k, opened), 'Option list did not close')
        log('read_back')
        return True, 'Exact list selection read back in dialog'
    except (RuntimeError, OSError) as error:
        trace['error'] = str(error)
        try:
            log(trace.get('stage', 'guard'))
        except OSError:
            pass
        return False, str(error)

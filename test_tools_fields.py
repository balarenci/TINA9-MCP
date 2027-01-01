"""Offline field tests. Every Win32 operation is replaced by a local fake."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import tools_fields as api


class Fields(unittest.TestCase):
    def setUp(self):
        self.classes = {1:'TFilterDesign', 2:'TEdit', 3:'TFloatEdit', 4:'TComboBox',
                        5:'TListBox', 6:'TCheckBox', 7:'TGroupButton', 8:'TRadioButton',
                        9:'TBitBtn', 10:'TUnknown', 11:'TStaticText'}
        self.style = {4:3, 6:3, 7:4, 8:9}
        self.state = {2:'', 3:' 1.5E-5 ', 4:0, 5:1, 6:0, 7:0, 8:1}
        self.caption = {1:'Filter Design', 6:'Enable', 7:'X', 8:'Y', 11:'Label'}
        self.items = ['A', 'B', '电阻']
        self.parent = {k:1 for k in self.classes if k != 1}
        self.disabled, self.masked = set(), set()
        self.limit = 32767
        self.calls, self.writes = [], []
        self.normalize = False
        self.guard_count = 0
        u = SimpleNamespace(GetParent=self.parent.get, GetDlgCtrlID=lambda k:100+k,
                            GetWindowLongW=lambda k,_:self.style.get(k,0),
                            IsChild=lambda h,k:self.parent.get(k)==h)
        patches = [
            patch.multiple(api.ui, create=True, u=u, process=99, pid=lambda k:99,
                           visible=lambda k:True, children=lambda h:list(self.parent),
                           enabled=lambda k,h:k not in self.disabled,
                           caption=lambda k,cls=False:self.classes[k] if cls else self.caption.get(k,'')),
            patch.object(api.parts, 'send', self.send), patch.object(api.time, 'sleep', lambda _:None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def guard(self):
        self.guard_count += 1
        return True

    def send(self, k, msg, x=0, y=0):
        self.calls.append((k,msg))
        if msg == 0xD2:
            return 42 if k in self.masked else 0
        if msg == 0xD5:
            return self.limit
        if msg == 13:
            value = self.state[k] if k != 4 else self.items[self.state[k]]
            y.value = value[:x-1]
            return len(y.value)
        if msg == 12:
            self.writes.append((k,msg))
            self.state[k] = y.value.strip() if self.normalize else y.value
            return 1
        if msg == 0xF0:
            return self.state[k]
        if msg == 0xF5:
            self.writes.append((k,msg))
            if k == 6:
                self.state[k] ^= 1
            else:
                self.assertIn(k, (7, 8))
                self.state[k], self.state[15-k] = 1, 0
            return 0
        if msg == 0x111:
            self.assertEqual((k,x), (1,0x10000+100+y))
            self.writes.append((k,msg))
            if self.normalize:
                self.state[y] = 0
            return 0
        codes = api.COMBO if k == 4 else api.LIST
        if msg == 0x157:return 0
        if msg == codes[0]:return len(self.items)
        if msg == codes[1]:return self.state[k]
        if msg == codes[2]:return len(self.items[x])
        if msg == codes[3]:
            y.value = self.items[x]
            return len(y.value)
        if msg == codes[4]:
            self.writes.append((k,msg))
            self.state[k] = x
            return x
        self.fail(f'Unexpected message {msg}')

    def edit(self, k, old, new):
        return api.change(1,k,old,new,self.guard)

    def test_roundtrip(self):
        for k, kind, new in [(2,'text','test'), (3,'text','2.5m'), (4,'choice',2),
                             (5,'list',2), (6,'check',1)]:
            before = api.describe(1,k)
            self.assertEqual(before['type'], kind)
            after = self.edit(k,before,new)
            self.assertEqual(after, dict(before,state=new))
            self.assertEqual(self.edit(k,new,before['state']), before)
        self.assertEqual(self.writes.count((1,0x111)), 4)
        self.assertGreater(self.guard_count, len(self.writes))

    def test_radio(self):
        self.assertEqual(self.edit(7,0,1)['type'], 'radio')
        with self.assertRaises(RuntimeError):self.edit(7,1,0)
        self.assertEqual(self.edit(8,0,1)['state'], 1)
        self.assertEqual(self.state[7], 0)

    def test_safety(self):
        for k, bits in [(2,0x20), (2,4), (3,0x800), (4,0x213), (5,0x50),
                        (5,0x800), (5,8), (5,0x2000), (6,11)]:
            with patch.dict(self.style, {k:bits}):
                self.assertFalse(api.describe(1,k)['editable'])
                with self.assertRaises(RuntimeError):self.edit(k,self.state[k],1)
        self.assertEqual(api.describe(1,9)['type'], 'button')
        self.assertEqual(api.describe(1,10)['type'], 'other')
        self.assertFalse(self.calls)
        self.masked.add(2)
        self.assertIsNone(api.describe(1,2)['state'])
        self.assertNotIn((2,13), self.calls)
        self.caption[11] = 'Password'
        self.assertIsNone(api.describe(1,3)['state'])
        self.assertNotIn((3,13), self.calls)
        self.assertFalse(self.writes)

    def test_limits_and_stale_state(self):
        for k, old, new in [(2,'','a\nb'), (2,'','C:\\x'), (2,'','secret'),
                            (2,'','x'*513), (3,self.state[3],'0;run'), (4,0,-1),
                            (5,1,3), (6,False,1), (6,0,True), (6,1,0), (6,0,2)]:
            with self.assertRaises(RuntimeError):self.edit(k,old,new)
        stale = api.describe(1,4)
        self.items.reverse()
        with self.assertRaises(RuntimeError):self.edit(4,stale,2)
        self.items[0] = 'x'*513
        self.assertIsNone(api.describe(1,4)['state'])
        self.state[2] = 'x'*513
        self.assertIsNone(api.describe(1,2)['state'])
        self.disabled.add(6)
        with self.assertRaises(RuntimeError):self.edit(6,0,1)
        self.assertFalse(self.writes)

    def test_guard_and_parent_change(self):
        with self.assertRaises(RuntimeError):api.change(1,2,'','a',lambda:False)
        self.assertFalse(self.calls)
        def guard():
            if self.writes:
                self.parent[4] = 12
        with self.assertRaises(RuntimeError):api.change(1,4,0,1,guard)
        self.assertEqual(self.writes, [(4,api.COMBO[4])])

    def test_native_limit_and_sensitive_labels(self):
        self.limit = 2
        with self.assertRaisesRegex(RuntimeError,'limit'):self.edit(2,'','abc')
        self.caption[11] = 'Enter PIN code'
        self.calls.clear()
        self.assertIsNone(api.describe(1,2)['state'])
        self.assertFalse(self.calls)
        self.assertFalse(self.writes)

    def test_editable_combo_and_no_selection(self):
        self.style[4] = 2
        self.assertEqual(self.edit(4,0,1)['type'], 'choice')
        self.state[5] = -1
        self.assertFalse(api.describe(1,5)['editable'])
        with self.assertRaises(RuntimeError):self.edit(5,-1,1)

    def test_exact_readback(self):
        self.normalize = True
        with self.assertRaisesRegex(RuntimeError,'readback'):self.edit(2,'',' test ')
        with self.assertRaisesRegex(RuntimeError,'readback'):self.edit(4,0,2)


if __name__ == '__main__':
    unittest.main()

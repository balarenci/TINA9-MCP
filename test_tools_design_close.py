"""Mock-only regression for the blank Design Tool question."""
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

import tools_design_close as d


class Match(TestCase):
    def setUp(self):
        self.names = {1:'InsideR_d34f_7go - Schematic Editor', 2:'Design Tool', 3:'Confirm',
                      5:'Cancel',6:'Yes',7:'No',8:'Restore component colors'}
        self.classes = {1:'TSchematicEditor',2:'TfrmDesignTool',3:'TDesignToolConfDlg',4:'TApplication',
                        5:'TBitBtn',6:'TBitBtn',7:'TBitBtn',8:'TCheckBox'}
        self.classes.update(dict(enumerate(['TPanel']*8 + ['TGroupBox'] + ['TBitBtn']*6
                                          + ['TButton','TMemo','TEdit','TStringGrid'], 20)))
        self.children = {2:list(range(20,39)),3:[5,6,7,8]}
        self.top = [1,2,3,4]
        self.fg = 3
        self.disabled = {2}
        u = SimpleNamespace(GetForegroundWindow=lambda:self.fg, GetWindow=lambda h,x:4,
                            IsWindowEnabled=lambda h:h not in self.disabled,
                            IsChild=lambda h,k:k in self.children[h], IsIconic=lambda h:False,
                            GetParent=lambda k:3 if k<20 else 2, GetWindowLongW=lambda h,x:0)
        ui = SimpleNamespace(editor=1, process=42, pid=lambda k:42, top=lambda:self.top,
                             children=lambda h:self.children[h],
                             caption=lambda h,cls=False:(self.classes if cls else self.names)[h])
        ctx = patch.multiple(d, ui=ui, u=u, _pixels=Mock())
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_exact_no_and_all_stamps(self):
        for disabled in ({2},{1,2}):
            self.disabled = disabled
            d._pixels.reset_mock()
            self.assertEqual(d.match(2,1,3), 7)
            self.assertCountEqual([x.args[1] for x in d._pixels.call_args_list], d.STAMPS)

    def test_wrong_caption_or_foreground(self):
        for k in self.names:
            with patch.dict(self.names,{k:'Changed'}):
                self.assertIsNone(d.match(2,1,3))
        self.fg = 2
        self.assertIsNone(d.match(2,1,3))

    def test_changed_during_read(self):
        d._pixels.side_effect = lambda k,c:self.disabled.add(7)
        self.assertIsNone(d.match(2,1,3))

    def test_any_pixel_failure(self):
        for cls in d.STAMPS:
            def fail(k,c):
                if cls==c:
                    raise RuntimeError('Changed')
            d._pixels.side_effect = fail
            self.assertIsNone(d.match(2,1,3))

    def test_unknown_popup_or_child(self):
        self.top.append(99)
        self.assertIsNone(d.match(2,1,3))
        self.top.pop()
        self.children[3].append(99)
        self.assertIsNone(d.match(2,1,3))


if __name__=='__main__':
    main()

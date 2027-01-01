"""Exercise exact command routing and short-lived cleanup tickets without desktop I/O."""
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

import tools_catalog as catalog
import tools_ops as op


class Commands(TestCase):
    def setUp(self):
        self.w, self.h, self.pid = 11, 22, 2004
        self.ids = {key: 701+n for n,key in enumerate(catalog.ROUTES)}
        self.now = 100.0
        self.clock = SimpleNamespace(monotonic=lambda:self.now, sleep=lambda _:None)
        self.u = SimpleNamespace(
            GetMenu=lambda _:31, GetMenuState=lambda menu,ident,mode:self.flags.get(ident,0),
            GetForegroundWindow=lambda:self.fg, GetWindow=lambda h,key:self.owner,
            GetWindowLongW=lambda k,key:0, IsWindowEnabled=lambda h:h not in self.disabled,
            IsIconic=lambda _:False, GetAsyncKeyState=lambda _:0)
        self.reset()
        for module,values in (
            (op.ui,dict(u=self.u,process=self.pid,editor=self.w,actions=lambda _:list(self.menu),
                        enabled=lambda k,h:k not in self.disabled, children=lambda h:list(self.kids[h]),
                        pid=lambda h:self.pid if h in self.classes else -1,
                        caption=lambda h,cls=False:(self.classes if cls else self.names)[h],
                        top=lambda:list(self.tops),visible=lambda h:h in self.tops,
                        post=self.post)),
            (op.lab,dict(u=self.u)),(op,dict(u=self.u,time=self.clock,_TICKETS={}))):
            ctx=patch.multiple(module,create=True,**values)
            ctx.start()
            self.addCleanup(ctx.stop)

    def reset(self):
        self.menu = [(route['path'],self.ids[key],'',True,True)
                     for key,route in catalog.ROUTES.items()]
        self.classes = {self.w:'TSchematicEditor',self.h:'TToolDialog',
                        41:'TBitBtn',42:'TButton',43:'TEdit',44:'TListBox'}
        self.names = {self.w:'copy - Schematic Editor',self.h:'Find Component',
                      41:'&Cancel',42:'&OK'}
        self.owner = self.w
        self.fg = self.w
        self.tops = [self.w]
        self.kids = {self.w:[],self.h:[41,42,43]}
        self.flags, self.disabled, self.posts = {},set(),[]
        self.effect = self.open_window
        self.close_effect = self.restore

    def post(self,h,msg,ident=0):
        self.posts.append((h,msg,ident))
        if msg==273:
            self.assertEqual(h,self.w)
            self.effect(ident)
        elif msg in (245,16):
            self.close_effect()
        else:
            self.fail('Unexpected message')

    def open_window(self,ident):
        self.fg=self.h
        self.tops.append(self.h)

    def restore(self):
        self.tops.remove(self.h)
        self.fg=self.w

    def switch(self,ident):
        self.flags[ident]=self.flags.get(ident,0)^8

    def run_tool(self,key='find_component',**kw):
        a=dict(pid=self.pid,window=self.w,title=self.names[self.w],execute=True)
        a.update(kw)
        return op.run('tina_tools_'+key,self.w,a)

    def close(self,result,**kw):
        a=dict(pid=self.pid,window=self.h,title=self.names[self.h],
               ticket=result['ticket'],execute=True)
        a.update(kw)
        return op.close(self.h,a)

    def test_all_26_previews_and_exact_dispatch(self):
        self.assertEqual(len(self.ids),26)
        for name,route in catalog.ROUTES.items():
            with self.subTest(name=name):
                self.reset()
                key=name.removeprefix('tina_tools_')
                kind=route['kind']
                self.names[self.h]=route['path'].partition('/')[2]
                preview=self.run_tool(key,execute=False)
                self.assertEqual(preview['preview'],name)
                self.assertEqual(preview['target']['path'],route['path'])
                self.assertFalse(preview['posted'] or self.posts)
                self.assertEqual(preview['needs_state'],kind=='toggle')
                self.assertEqual(preview['confirm_required'],kind in ('library','document','protection'))
                args={}
                if kind=='toggle':
                    self.effect=self.switch
                    args.update(expected=0,index=1)
                if preview['confirm_required']:
                    args['confirm']=route['path']
                result=self.run_tool(key,**args)
                self.assertTrue(result['posted'])
                self.assertEqual(self.posts,[(self.w,273,self.ids[name])])
                self.assertEqual(result['verified'],kind in ('open','toggle'))
                if kind=='open':
                    self.assertEqual(result['effect'],'window_opened')
                    self.assertTrue(result['window_matched'])
                if kind=='toggle':
                    self.assertEqual(result['effect'],'state_changed')
                    self.assertTrue(result['after'])

    def test_confirm_is_path_exact_for_all_seven_guarded_routes(self):
        count=0
        for name,route in catalog.ROUTES.items():
            if route['kind'] in ('document','library','protection'):
                count+=1
                for confirm in (None,True,route['path'].casefold(),route['path']+' '):
                    with self.subTest(name=name,confirm=confirm),self.assertRaises(RuntimeError):
                        self.run_tool(name.removeprefix('tina_tools_'),confirm=confirm)
        self.assertEqual(count,7)
        self.assertFalse(self.posts)

    def test_both_toggles_idempotent_in_both_directions(self):
        self.effect=self.switch
        for key in ('dock_netlist_editor','lock_schematic_editor'):
            for old,new in [(0,1),(1,0)]:
                self.posts.clear()
                result=self.run_tool(key,expected=old,index=new)
                self.assertIs(result['after'],bool(new))
                repeat=self.run_tool(key,expected=new,index=new)
                self.assertEqual(repeat['effect'],'already_set')
                self.assertFalse(repeat['posted'])
                with self.assertRaises(RuntimeError):
                    self.run_tool(key,expected=old,index=new)
                self.assertEqual(self.posts,[(self.w,273,self.ids['tina_tools_'+key])])

    def test_invalid_toggle_and_unconfirmed_effect(self):
        for args in [{},dict(expected=0),dict(index=0),dict(index=1,expected=False),
                     dict(index=2,expected=0),dict(index=1,expected=1)]:
            with self.assertRaises(RuntimeError):
                self.run_tool('dock_netlist_editor',**args)
        self.assertFalse(self.posts)
        self.effect=lambda _:None
        result=self.run_tool('dock_netlist_editor',index=1,expected=0)
        self.assertFalse(result['verified'])
        self.assertEqual(result['effect'],'state_unconfirmed')
        self.assertEqual(len(self.posts),1)

    def test_disabled_focus_and_editor_identity(self):
        for kw in ({'pid':2003},{'window':50},{'title':'other'}):
            with self.assertRaises(RuntimeError):
                self.run_tool(**kw)
        self.fg=777
        with self.assertRaises(RuntimeError):
            self.run_tool()
        self.fg=self.w
        self.flags[self.ids['tina_tools_find_component']]=3
        self.assertFalse(self.run_tool(execute=False)['target']['available'])
        with self.assertRaises(RuntimeError):
            self.run_tool()
        self.assertFalse(self.posts)

    def test_route_change_before_post(self):
        name='tina_tools_find_component'
        row=op._row(self.w,name)
        with patch.object(op,'_row',side_effect=[row,dict(row,id=999)]):
            with self.assertRaises(RuntimeError):
                self.run_tool()
        self.assertFalse(self.posts)

    def test_cancel_ticket_preview_use_and_replay(self):
        result=self.run_tool()
        self.assertEqual(result['close_action'],'cancel')
        self.assertFalse(self.close(result,execute=False)['posted'])
        self.assertEqual(len(self.posts),1)
        closed=self.close(result)
        self.assertTrue(closed['verified'] and closed['closed'] and closed['editor_restored'])
        self.assertEqual(self.posts[-1],(41,245,0))
        with self.assertRaises(RuntimeError):
            self.close(result)
        self.assertEqual(len(self.posts),2)

    def test_expired_forged_and_wrong_session_tickets(self):
        result=self.run_tool()
        for kw in ({'ticket':'fake'},{'pid':99},{'window':self.w},{'title':'other'}):
            with self.assertRaises(RuntimeError):
                self.close(result,**kw)
        self.now+=result['expires_in']
        with self.assertRaises(RuntimeError):
            self.close(result)
        self.assertEqual(len(self.posts),1)

    def test_stale_close_target_or_focus(self):
        for change in ('editor','owner','focus','controls','cancel_label','cancel_disabled'):
            with self.subTest(change=change):
                self.reset()
                result=self.run_tool()
                if change=='editor':
                    self.names[self.w]='other - Schematic Editor'
                elif change=='owner':
                    self.owner=55
                elif change=='focus':
                    self.fg=self.w
                elif change=='controls':
                    self.kids[self.h].append(44)
                elif change=='cancel_label':
                    self.names[41]='Yes'
                else:
                    self.disabled.add(41)
                with self.assertRaises(RuntimeError):
                    self.close(result)
                self.assertEqual(len(self.posts),1)

    def test_unclassified_and_preexisting_windows(self):
        self.names[self.h]='Unexpected tool'
        # An unrelated, nonmodal form must not receive a cancellation ticket,
        # even when a unique Cancel button is visible.
        self.kids[self.h]=[41,42,43]
        result=self.run_tool()
        self.assertEqual(result['effect'],'unclassified_window')
        self.assertNotIn('ticket',result)
        self.assertFalse(result['verified'])
        self.reset()
        self.tops.append(self.h)
        result=self.run_tool()
        self.assertEqual(result['effect'],'existing_window_focused')
        self.assertNotIn('ticket',result)

    def test_unmatched_modal_must_be_owned_by_editor(self):
        def modal(ident):
            self.disabled.add(self.w)
            self.open_window(ident)
        for owner in (self.w,999):
            self.reset()
            self.names[self.h]='Unrecognized options'
            self.owner=owner
            self.effect=modal
            report=self.run_tool()
            self.assertFalse(report['verified'])
            if owner==self.w:
                self.assertEqual(report['close_action'],'cancel')
            else:
                self.assertNotIn('ticket',report)

    def rack(self,key='component_bar_editor',labels=('&Yes','&No'),*,cancel=True):
        self.reset()
        # Mock only the pixel match for "The changes you have made will be discarded. Continue?"
        check=patch.object(op,'_discard_question',return_value=True)
        self.discard_match=check.start()
        self.addCleanup(check.stop)
        self.prompt=55
        self.classes.update({self.h:'TfrmEditCompRack',self.prompt:'TMessageForm'})
        self.names.update({self.h:'Component Bar Editor' if key=='component_bar_editor' else 'Find Component',
                           self.prompt:'Confirm'})
        self.kids[self.prompt]=list(range(61,61+len(labels)))
        for k,label in zip(self.kids[self.prompt],labels):
            self.classes[k]='TButton'
            self.names[k]=label
        if not cancel:
            self.kids[self.h].remove(41)
        self.modal_owner=self.h
        self.u.GetWindow=lambda h,_:self.modal_owner if h==self.prompt else self.w

        def show_prompt():
            self.disabled.update((self.w,self.h))
            self.fg=self.prompt
            if self.prompt not in self.tops:
                self.tops.append(self.prompt)
            self.close_effect=self.return_to_editor

        self.close_effect=show_prompt
        return self.run_tool(key)

    def return_to_editor(self):
        self.tops=[self.w]
        self.fg=self.w
        self.disabled.clear()

    def second_close(self,prompt,**kw):
        args=dict(pid=self.pid,window=self.prompt,title=self.names[self.prompt],
                  ticket=prompt['ticket'],execute=True)
        args.update(kw)
        return op.close(self.prompt,args)

    def test_component_bar_cancel_and_explicit_discard_have_distinct_single_use_tickets(self):
        for labels,yes in [(('&Yes','&No'),61),(('&No','&Yes'),62)]:
            with self.subTest(labels=labels):
                rack=self.rack(labels=labels)
                with self.assertRaises(RuntimeError):
                    self.close(rack,confirm='discard_component_bar_changes')
                self.assertEqual(len(self.posts),1)
                first=self.close(rack)
                self.assertFalse(first['closed'] or first['verified'] or first['editor_restored'])
                self.assertEqual(self.posts[1:],[(41,245,0)])
                follow=first['followup']
                self.assertEqual(follow['cls'],'TMessageForm')
                self.assertEqual(follow['window'],self.prompt)
                self.assertNotEqual(rack['ticket'],follow['ticket'])
                self.assertEqual(follow['action'],'discard_component_bar_changes')
                preview=self.second_close(follow,execute=False)
                self.assertTrue(preview['confirm_required'])
                self.assertFalse(preview['posted'])
                with self.assertRaises(RuntimeError):
                    self.close(rack)
                for kw in ({},{'confirm':True},{'confirm':'No'},{'confirm':'Yes'},
                           {'confirm':'discard_component_bar_changes '}):
                    with self.assertRaises(RuntimeError):
                        self.second_close(follow,**kw)
                self.assertEqual(self.posts[1:],[(41,245,0)])
                result=self.second_close(follow,confirm='discard_component_bar_changes')
                self.assertTrue(result['closed'] and result['editor_restored'] and result['verified'])
                with self.assertRaises(RuntimeError):
                    self.second_close(follow,confirm='discard_component_bar_changes')
                self.assertEqual(self.posts[1:],[(41,245,0),(yes,245,0)])

    def test_component_bar_unknown_question_gets_no_ticket(self):
        rack=self.rack()
        self.discard_match.return_value=False
        first=self.close(rack)
        self.discard_match.assert_called_with(self.prompt)
        self.assertFalse(first['verified'])
        self.assertNotIn('ticket',first.get('followup',{}))
        self.assertFalse(op._TICKETS)
        self.assertEqual(self.posts[1:],[(41,245,0)])

    def test_component_bar_rechecks_question_before_discard(self):
        follow=self.close(self.rack())['followup']
        self.discard_match.assert_called_with(self.prompt)
        self.discard_match.reset_mock()
        self.discard_match.return_value=False
        with self.assertRaises(RuntimeError):
            self.second_close(follow,confirm='discard_component_bar_changes')
        self.discard_match.assert_called_with(self.prompt)
        self.assertEqual(self.posts[1:],[(41,245,0)])

    def test_component_bar_requires_both_windows_closed_and_editor_restored(self):
        for remaining in ('rack','prompt','unrestored'):
            with self.subTest(remaining=remaining):
                follow=self.close(self.rack())['followup']
                def partial():
                    self.return_to_editor()
                    if remaining=='unrestored':
                        self.disabled.add(self.w)
                    else:
                        self.tops.append(self.h if remaining=='rack' else self.prompt)
                self.close_effect=partial
                result=self.second_close(follow,confirm='discard_component_bar_changes')
                self.assertFalse(result['verified'])
                self.assertEqual(result['closed'],remaining=='unrestored')
                self.assertEqual(result['editor_restored'],remaining!='unrestored')
                with self.assertRaises(RuntimeError):
                    self.second_close(follow,confirm='discard_component_bar_changes')
                self.assertEqual(self.posts[1:],[(41,245,0),(61,245,0)])

    def test_component_bar_second_ticket_refuses_changed_identity(self):
        for change in ('pid','window','title','buttons','owner','parent_title','parent_enabled',
                       'parent_gone','editor_enabled','focus','expired'):
            with self.subTest(change=change):
                follow=self.close(self.rack())['followup']
                args=dict(confirm='discard_component_bar_changes')
                if change=='pid':args.update(pid=self.pid+1)
                if change=='window':args.update(window=self.h)
                if change=='title':args.update(title='Changed')
                if change=='buttons':self.names[62]='Sure'
                if change=='owner':self.modal_owner=987
                if change=='parent_title':self.names[self.h]='Changed rack'
                if change=='parent_enabled':self.disabled.remove(self.h)
                if change=='parent_gone':self.tops.remove(self.h)
                if change=='editor_enabled':self.disabled.remove(self.w)
                if change=='focus':self.fg=self.w
                if change=='expired':self.now+=follow['expires_in']
                with self.assertRaises(RuntimeError):
                    self.second_close(follow,**args)
                self.assertEqual(self.posts[1:],[(41,245,0)])

    def test_component_bar_no_confirmation_for_unrelated_prompt_or_route(self):
        for change in ('other_tool','close_view','other_rack','other_dialog','preexisting','foreign',
                       'extra_dialog','wrong_owner','extra_edit','disabled_button','disabled_prompt'):
            with self.subTest(change=change):
                rack=self.rack(key='find_component' if change=='other_tool' else 'component_bar_editor',
                               cancel=change!='close_view')
                if change=='other_rack':
                    # Keep the caption match but issue a fresh ticket for a different class.
                    self.restore()
                    self.classes[self.h]='TUnknownRack'
                    rack=self.run_tool('component_bar_editor')
                if change=='other_dialog':self.classes[self.prompt]='TMessageDlg'
                if change=='preexisting':self.tops.append(self.prompt)
                if change=='extra_dialog':
                    show=self.close_effect
                    self.classes[77]='TOther'
                    self.close_effect=lambda:(show(),self.tops.append(77))
                if change=='wrong_owner':self.modal_owner=999
                if change=='extra_edit':self.kids[self.prompt].append(43)
                if change=='disabled_button':self.disabled.add(62)
                if change=='disabled_prompt':self.disabled.add(self.prompt)
                pid=op.ui.pid
                with patch.object(op.ui,'pid',side_effect=lambda h:self.pid+1 if change=='foreign' and h==self.prompt else pid(h)):
                    result=self.close(rack)
                self.assertFalse(result['verified'])
                self.assertNotIn('ticket',result.get('followup',{}))
                self.assertFalse(op._TICKETS)
                self.assertEqual([p for p in self.posts if p[1]!=273],
                                 [(self.h,16,0)] if change=='close_view' else [(41,245,0)])

    def test_component_bar_unknown_confirmation_buttons(self):
        for labels in [(),('No',),('Yes',),('OK','Cancel'),('Yes','No','Ignore'),('Yes','No','No'),
                       ('Yes','No','Cancel'),('是','No'),('是','否'),('是','否','取消')]:
            with self.subTest(labels=labels):
                result=self.close(self.rack(labels=labels))
                self.assertFalse(result['verified'])
                self.assertEqual(result['followup']['action'],'inspect')
                self.assertNotIn('ticket',result['followup'])
                self.assertFalse(op._TICKETS)
                self.assertEqual(self.posts[1:],[(41,245,0)])

    def test_no_close_for_confirmation_or_duplicate_cancel(self):
        self.classes[self.h]='TMessageForm'
        self.names.update({41:'Yes',42:'No'})
        result=self.run_tool()
        self.assertEqual(result['effect'],'notice')
        self.assertNotIn('ticket',result)
        self.reset()
        self.names[42]='Cancel'
        self.assertNotIn('ticket',self.run_tool())

    def test_close_matched_view_only_and_never_dismiss_unclassified_notice(self):
        self.kids[self.h]=[42]
        result=self.run_tool()
        self.assertEqual(result['close_action'],'close_view')
        self.assertTrue(self.close(result)['verified'])
        self.assertEqual(self.posts[-1],(self.h,16,0))
        for cls in ('TMessageForm','TMessageDlg','TErrorDlg','TDesignToolConfDlg','TMessageBoxDlg','#32770'):
            self.reset()
            self.classes[self.h]=cls
            self.kids[self.h]=[42]
            result=self.run_tool()
            self.assertEqual(result['effect'],'notice')
            self.assertNotIn('ticket',result)
            self.assertEqual(len(self.posts),1)
        self.reset()
        self.classes[self.h]='TDesignToolConfDlg'
        self.names[self.h]='Confirm'
        self.kids[self.h]=[41,42]
        result=self.run_tool('design_tool')
        self.assertEqual(result['effect'],'notice')
        self.assertNotIn('ticket',result)

    def test_no_close_retry_when_view_remains_visible(self):
        self.close_effect=lambda:None
        result=self.run_tool()
        closed=self.close(result)
        self.assertFalse(closed['closed'] or closed['verified'])
        with self.assertRaises(RuntimeError):
            self.close(result)
        self.assertEqual(len(self.posts),2)

    def test_focus_leaves_process_and_layout_changes(self):
        self.effect=lambda _:setattr(self,'fg',777)
        report=self.run_tool()
        self.assertEqual(report['effect'],'external_foreground')
        self.assertNotIn('ticket',report)
        self.reset()
        self.effect=lambda _:self.kids[self.w].append(44)
        report=self.run_tool('netlist_editor')
        self.assertEqual(report['effect'],'layout_changed')
        self.assertFalse(report['verified'])
        self.assertEqual(report['new_classes'],{'TListBox':1})


if __name__ == '__main__':
    main()

"""Offline integration tests of Tools tickets, field operations and child cancellation."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import tools_inside as api


class Inside(unittest.TestCase):
    def setUp(self):
        self.cls = {1:'TSchematicEditor', 2:'TAnalog_form1', 3:'TMessageForm', 4:'TApplication',
                    11:'TEdit', 12:'TCheckBox', 13:'TGroupButton', 14:'TGroupButton',
                    15:'TButton', 16:'TBitBtn', 17:'TButton', 18:'TUnknown', 19:'TGroupButton',
                    31:'TButton', 32:'TButton'}
        self.names = {1:'test - Schematic Editor', 2:'Filter Design', 3:'Check result',
                      12:'Input', 13:'A', 14:'B', 15:'Check', 16:'Cancel', 17:'Apply',
                      19:'C', 31:'Cancel', 32:'OK'}
        self.values = {11:'100', 12:0, 13:0, 14:1, 19:1}
        self.styles = {12:3, 13:4, 14:4, 19:4}
        self.children = {1:[], 2:list(range(11,19)), 3:[31,32]}
        self.owners = {1:4, 2:1, 3:2}
        self.disabled = set()
        self.foreground = 2
        self.tops = [1,2]
        self.writes, self.reads = [], []
        self.now = 100.
        self.args = dict(ticket='current', pid=42, window=2, title=self.names[2])
        def install(target, **kwargs):
            p = patch.multiple(target, create=True, **kwargs)
            p.start()
            self.addCleanup(p.stop)
        def parent(k):
            return next((h for h,kids in self.children.items() if k in kids), 0)
        win = SimpleNamespace(GetForegroundWindow=lambda:self.foreground,
                              IsWindowEnabled=lambda k:k not in self.disabled,
                              IsIconic=lambda k:False,
                              GetWindow=lambda k,_:self.owners.get(k,0),
                              IsChild=lambda h,k:k in self.children.get(h,[]),
                              GetParent=parent, GetDlgCtrlID=lambda k:k,
                              GetWindowLongW=lambda k,_:self.styles.get(k,0))
        clock = SimpleNamespace(monotonic=lambda:self.now, sleep=lambda _:None)
        install(api, u=win, time=clock, _CHILD={})
        install(api.ops, u=win, time=clock, _TICKETS={})
        install(api.fields, time=clock)
        install(api.lab, guard=self.guard)
        install(api.parts, send=self.send)
        install(api.ui, u=win, editor=1, process=42, pid=lambda k:42 if k in self.cls else 0,
                caption=lambda k,cls=False:self.cls[k] if cls else self.names.get(k,''),
                top=lambda:list(self.tops), children=lambda k:list(self.children.get(k,[])),
                enum=lambda k:list(self.children.get(k,[])),
                visible=lambda k:k in self.tops or parent(k) in self.tops,
                enabled=lambda k,h:k not in self.disabled and h not in self.disabled,
                post=self.post, wait=self.wait, actions=self.no_menu)
        self.ticket()

    def no_menu(self, *_):
        self.fail('A standalone form must not enumerate menu actions')

    def guard(self, h):
        if h != self.foreground or h not in self.tops or h in self.disabled:
            raise RuntimeError('Lost foreground')

    def wait(self, test, msg, *_):
        if not test():
            raise RuntimeError(msg)

    def ticket(self, key='filter_design'):
        stamp = api.ops._fingerprint(2)
        api.ops._TICKETS['current'] = (self.now,1,self.names[1],2,stamp,('cancel',16),'tina_tools_'+key)

    def send(self, k, msg, x=0, y=0):
        if msg in (12,0xF5):
            self.writes.append((k,msg))
            if msg == 12:
                self.assertEqual(k,11)
                self.values[k] = y.value
                return 1
            if k == 12:
                self.values[k] ^= 1
            else:
                self.assertIn(k,(13,14))
                self.values[k], self.values[27-k] = 1,0
            return 0
        self.reads.append((k,msg))
        if msg == 0xD2:return 0
        if msg == 0xD5:return 256
        if msg == 0xF0:return self.values[k]
        if msg == 13:
            self.assertEqual(k,11)
            y.value = self.values[k]
            return len(y.value)
        self.fail(f'Unexpected simulated message {msg}')

    def post(self, k, msg):
        self.assertEqual(msg,245)
        self.writes.append((k,msg))
        if k == 15:
            self.tops.append(3)
            self.disabled.add(2)
            self.foreground = 3
        elif k == 31:
            self.tops.remove(3)
            self.disabled.remove(2)
            self.foreground = 2
        else:
            self.fail('Unexpected click')

    def inventory(self, **extra):
        return api.dispatch('tina_inside_map',2,dict(self.args,**extra))

    def action(self, control, **extra):
        a = dict(self.args,feature='control:'+str(control),**extra)
        return api.dispatch('tina_inside_action',2,a)

    def child(self, args, execute=False):
        return api.dispatch('tina_inside_child',3,dict(args,execute=execute,ticket='current'))

    def test_missing_expired_wrong_route_and_wrong_form(self):
        for bad in (dict(ticket='missing'), dict(pid=7), dict(window=1), dict(title='Fake')):
            with self.assertRaises(RuntimeError):self.inventory(**bad)
        self.now += api.ops._TTL
        with self.assertRaises(RuntimeError):self.inventory()
        for key in ('renumber_components', 'unlisted', 'component_explorer'):
            self.ticket(key)
            with self.assertRaises(RuntimeError):self.inventory()
        self.assertFalse(self.reads or self.writes)

    def test_stale_form_and_editor(self):
        for key in (1,2,16):
            with patch.dict(self.names,{key:'Changed'}), self.assertRaises(RuntimeError):
                self.action(11,probe=True,execute=True)
        self.foreground = 1
        with self.assertRaises(RuntimeError):self.inventory()
        self.foreground = 2
        self.children[2].remove(17)
        with self.assertRaises(RuntimeError):self.inventory()
        self.assertFalse(self.reads or self.writes)

    def test_standalone_form_disabled_and_unknown(self):
        self.disabled.add(12)
        result = self.inventory()
        self.assertEqual(result['tool'],'filter_design')
        rows = {x['control']:x for x in result['features']}
        self.assertEqual(rows[12]['reason'],'disabled')
        self.assertTrue(rows[11]['auto'])
        self.assertTrue(rows[15]['actionable'])
        for k in (12,16,17,18):
            self.assertFalse(rows[k]['actionable'])
            with self.assertRaises(RuntimeError):self.action(k,probe=True,execute=True)
        self.assertFalse(self.writes)

    def test_preview_and_restoration(self):
        original = dict(self.values)
        for k in (11,12,13):
            self.assertTrue(self.action(k,probe=True)['preview'])
        self.assertFalse(self.writes)
        for k in (11,12,13):
            result = self.action(k,probe=True,execute=True)
            self.assertTrue(result['verified'] and result['restored'])
            self.assertEqual(self.values,original)
        self.assertEqual([k for k,_ in self.writes],[11,11,12,12,13,14])

    def test_ambiguous_radio_restoration(self):
        self.children[2].append(19)
        self.ticket()
        rows = {x['control']:x for x in self.inventory()['features']}
        self.assertFalse(rows[13]['auto'])
        with self.assertRaises(RuntimeError):self.action(13,probe=True,execute=True)
        self.assertFalse(self.writes)

    def test_readback_failure_restores_but_does_not_claim_success(self):
        change = api.fields.change
        original = dict(self.values)
        def fail_once(*args):
            result = change(*args)
            if len(self.writes) == 1:
                raise RuntimeError('simulated readback failure')
            return result
        with patch.object(api.fields, 'change', fail_once):
            with self.assertRaisesRegex(RuntimeError,'simulated readback failure'):
                self.action(11,probe=True,execute=True)
        self.assertEqual(self.writes,[(11,12),(11,12)])
        self.assertEqual(self.values,original)

    def test_foreign_value_during_probe_is_not_overwritten(self):
        change = api.fields.change
        def interrupted(*args):
            result = change(*args)
            self.values[11] = 'external'
            return result
        with patch.object(api.fields, 'change', interrupted):
            with self.assertRaises(RuntimeError):
                self.action(11,probe=True,execute=True)
        self.assertEqual(self.writes,[(11,12)])
        self.assertEqual(self.values[11],'external')

    def test_explicit_edit_rejects_stale_value(self):
        self.inventory()
        self.values[11] = '200'
        with self.assertRaises(RuntimeError):self.action(11,before='100',value='101',execute=True)
        with self.assertRaises(RuntimeError):self.action(11,probe=True,value='101',execute=True)
        self.assertFalse(self.writes)
        answer = self.action(11,before='200',value='201',execute=True)
        self.assertTrue(answer['verified'])
        self.assertFalse(answer['restored'])
        self.assertEqual(self.values[11],'201')
        self.assertEqual(self.writes,[(11,12)])

    def test_child_cancel_rebind_and_one_time_use(self):
        self.cls.update({3:'TResponse_form1',32:'TBitBtn',33:'TMemo',34:'TMemo',35:'TMemo'})
        self.children[3].extend([33,34,35])
        self.names.update({3:'Filter check',32:'Draw'})
        self.owners.update({3:4,2:4,1:4})
        self.ticket()
        result = self.action(15,execute=True)
        child = result['child']
        self.assertEqual(self.writes,[(15,245)])
        self.assertTrue(self.child(child)['can_cancel'])
        self.assertEqual(self.foreground,3)
        self.assertTrue(self.child(child,True)['verified'])
        self.assertEqual(self.foreground,2)
        self.assertEqual(self.writes,[(15,245),(31,245)])
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.assertEqual(self.inventory()['tool'],'filter_design')

    def test_changed_ambiguous_or_expired_child(self):
        self.names[32] = 'Close'
        child = self.action(15,execute=True)['child']
        self.assertFalse(self.child(child)['can_cancel'])
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.names[32] = 'OK'
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.names[32] = 'Close'
        self.now += api.ops._TTL
        with self.assertRaises(RuntimeError):self.child(child)
        self.assertEqual(self.writes,[(15,245)])

    def test_foreign_child_and_incorrect_parent(self):
        child = self.action(15,execute=True)['child']
        with self.assertRaises(RuntimeError):self.child(dict(child,control=4),True)
        with self.assertRaises(RuntimeError):self.child(dict(child,pid=13),True)
        self.owners[3] = 9
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.assertEqual(self.writes,[(15,245)])

    def logic(self):
        self.cls[2]='Tintroduction_form'
        self.names[15]='Truth table'
        self.values[11]='0'
        self.ticket('logic_design')

    def test_invalid_logic_variable_count_never_runs_automatically(self):
        self.logic()
        for count,can_test in [('0',False),('',False),('1',False),('A',False),('3',True)]:
            self.values[11]=count
            item=next(row for row in self.inventory()['features'] if row['control']==15)
            self.assertEqual(item['auto'],can_test)
        self.assertFalse(self.writes)

    def test_only_the_known_logic_validation_may_be_acknowledged(self):
        self.logic()
        self.cls.update({3:'#32770',31:'Button',32:'Static'})
        self.names.update({3:'Error',31:'确定',32:'The number of the variables is minimum 2'})
        api.u.GetDlgCtrlID={31:2,32:65535}.get
        child=self.action(15,execute=True)['child']
        self.assertTrue(self.child(child)['validation'])
        self.names[32]='Another error'
        self.assertFalse(self.child(child)['can_cancel'])
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.names[32]='The number of the variables is minimum 2'
        self.assertTrue(self.child(child,True)['verified'])
        self.assertEqual(self.writes,[(15,245),(31,245)])

    def notice_menu(self,key,path):
        self.cls[2]=api.CLASSES[key]
        self.owners.update({3:2 if path=='Edit/Find...' else 4,2:4})
        self.ticket(key)
        item=dict(feature='menu:'+path,path=path,name=path,kind='menu',enabled=True,actionable=True,reason='')
        def invoke(*args):
            self.post(15,245)
            # Even a positive upstream observation must not certify an operation blocked by a notice.
            return dict(verified=True,posted=True,effect='dialog_opened')
        with patch.object(api,'inventory',return_value=[item]),patch.object(api.menus,'invoke',side_effect=invoke):
            return api.dispatch('tina_inside_action',2,dict(self.args,feature=item['feature'],execute=True))

    def resources(self,path='File/Save Flowchart Picture As...'):
        self.cls.update({3:'#32770',31:'Button',32:'Static',33:'Static'})
        self.names.update({3:'TINA',31:'确定',32:'Out of system resources.',33:''})
        self.children[3]=[33,31,32]
        api.u.GetDlgCtrlID={31:2,32:65535,33:20}.get
        return self.notice_menu('flowchart_editor',path)

    def test_resource_notice_is_not_picture_export_success(self):
        reply=self.resources()
        self.assertFalse(reply['verified'] or reply['operation_verified'])
        self.assertEqual(reply['effect'],'flowchart_out_of_resources')
        self.assertEqual(api.classify_notice(2,3),reply['notice'])
        preview=self.child(reply['child'])
        self.assertTrue(preview['can_cancel'] and preview['validation'])
        self.assertFalse(preview['notice']['manual_only'])
        self.assertEqual(self.writes,[(15,245)])
        result=self.child(reply['child'],True)
        self.assertTrue(result['verified'])
        self.assertFalse(result['operation_verified'])
        self.assertEqual(result['effect'],'dismissed_error')
        self.assertEqual(self.writes,[(15,245),(31,245)])
        with self.assertRaises(RuntimeError):self.child(reply['child'],True)

    def test_resource_notice_wrong_route_never_clicked(self):
        reply=self.resources('File/Save Flowchart As...')
        self.assertTrue(reply['notice']['manual_only'])
        self.assertFalse(self.child(reply['child'])['can_cancel'])
        with self.assertRaises(RuntimeError):self.child(reply['child'],True)
        self.assertEqual(self.writes,[(15,245)])

    def test_unknown_prompt_cannot_become_actionable_after_ticket_issue(self):
        self.logic()
        self.cls.update({3:'#32770',31:'Button',32:'Static'})
        self.names.update({3:'Error',31:'确定',32:'Other error'})
        api.u.GetDlgCtrlID={31:2,32:65535}.get
        child=self.action(15,execute=True)['child']
        self.names[32]='The number of the variables is minimum 2'
        self.assertFalse(self.child(child)['can_cancel'])
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.assertEqual(self.writes,[(15,245)])

    def test_known_native_open_dialog_is_not_an_error(self):
        self.cls.update({3:'#32770',31:'Button',32:'Button',33:'Edit',34:'ComboBox'})
        self.names.update({3:'Open',31:'Cancel',32:'&Open'})
        self.children[3]=[31,32,33,34]
        api.u.GetDlgCtrlID={31:2,32:1,33:1152,34:1136}.get
        result=self.notice_menu('design_tool','File/Open...')
        self.assertNotIn('notice',result)
        self.assertIsNone(api.classify_notice(2,3))
        self.assertTrue(self.child(result['child'])['can_cancel'])
        self.assertEqual(self.child(result['child'],True)['effect'],'cancelled_child')
        self.assertEqual(self.writes,[(15,245),(31,245)])

    def test_known_native_find_dialog_is_not_an_error(self):
        self.cls.update({3:'#32770',31:'Button',32:'Button',33:'Edit'})
        self.names.update({3:'Find',31:'Cancel',32:'Find Next'})
        self.children[3]=[31,32,33]
        api.u.GetDlgCtrlID={31:2,32:1,33:1152}.get
        result=self.notice_menu('interpreter','Edit/Find...')
        self.assertNotIn('notice',result)
        self.assertIsNone(api.classify_notice(2,3))
        self.assertTrue(self.child(result['child'])['can_cancel'])
        self.assertEqual(self.child(result['child'],True)['effect'],'cancelled_child')
        self.assertEqual(self.writes,[(15,245),(31,245)])

    def flow_options(self):
        self.cls.update({3:'TdlgFlowChartOptions',31:'TBitBtn',32:'TBitBtn',33:'TBitBtn'})
        self.names.update({3:'Options Dialog',31:'Cancel',32:'OK',33:'&Help'})
        self.children[3]=[33,31,32]
        return self.notice_menu('flowchart_editor','Tools/Options')

    def test_flowchart_options_matches_only_cancel_and_never_probes_or_submits(self):
        result=self.flow_options()
        self.assertTrue(api.menus._expected_dialog(2,3,'Tools/Options'))
        self.assertNotIn('notice',result)
        preview=self.child(result['child'])
        self.assertTrue(preview['can_cancel'])
        self.assertFalse(preview['validation'])
        self.assertNotIn('features',preview)
        for k in (32,33):
            with self.assertRaises(RuntimeError):
                self.child(dict(result['child'],feature='control:'+str(k)),True)
        self.assertEqual(self.writes,[(15,245)])
        self.assertEqual(self.child(result['child'],True)['effect'],'cancelled_child')
        self.assertEqual(self.writes,[(15,245),(31,245)])

    def test_flowchart_options_rejects_unexpected_route_owner_buttons_or_layout(self):
        result=self.flow_options()
        check=lambda:api.menus._expected_dialog(2,3,'Tools/Options')
        self.assertFalse(api.menus._expected_dialog(2,3,'Settings'))
        for field,change in ((self.cls,{2:'TEquEditor'}),(self.cls,{3:'TMessageForm'}),
                             (self.cls,{4:'TForm'}),(self.cls,{33:'TButton'}),
                             (self.names,{3:'Options'}),(self.names,{33:'Help'}),
                             (self.names,{32:'Cancel'}),(self.owners,{3:2}),
                             (self.children,{3:[31,32]}),(self.children,{3:[31,32,33,15]})):
            with patch.dict(field,change):
                self.assertFalse(check(),change)
                with self.assertRaises(RuntimeError):self.child(result['child'],True)
        self.disabled.clear()
        self.assertFalse(check())
        self.disabled.update([2,31])
        self.assertFalse(check())
        with self.assertRaises(RuntimeError):self.child(result['child'],True)
        self.assertEqual(self.writes,[(15,245)])

    def test_resource_notice_requires_exact_ids_text_ownership_and_no_hidden_controls(self):
        child=self.resources()['child']
        for mapping in ({31:1,32:65535,33:20},{31:2,32:3,33:20},{31:2,32:65535,33:21}):
            with patch.object(api.u,'GetDlgCtrlID',mapping.get):
                self.assertFalse(self.child(child)['can_cancel'])
                with self.assertRaises(RuntimeError):self.child(child,True)
        for change in ({32:'Out of system resources'},{33:'Different'},{32:'A private notice'}):
            with patch.dict(self.names,change):
                result=self.child(child)
                self.assertFalse(result['can_cancel'])
                self.assertNotIn('private',repr(result))
                with self.assertRaises(RuntimeError):self.child(child,True)
        with patch.object(api.ui,'enum',return_value=[31,32,33,34]):
            self.assertFalse(self.child(child)['can_cancel'])
            with self.assertRaises(RuntimeError):self.child(child,True)
        with patch.dict(self.cls,{2:'TI_Class'}):
            self.assertTrue(api.classify_notice(2,3)['manual_only'])
        with patch.dict(self.owners,{3:1}):
            self.assertTrue(api.classify_notice(2,3)['manual_only'])
        self.disabled.add(31)
        self.assertTrue(api.classify_notice(2,3)['manual_only'])
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.assertEqual(self.writes,[(15,245)])

    def test_resource_notice_changed_between_guard_and_post(self):
        child=self.resources()['child']
        original=api.ui.caption
        def caption(k,cls=False):
            if k==32 and not cls:
                text=self.names[k]
                self.names[k]='Changed warning'
                return text
            return original(k,cls)
        with patch.object(api.ui,'caption',side_effect=caption),self.assertRaises(RuntimeError):
            self.child(child,True)
        self.assertEqual(self.writes,[(15,245)])

    def test_design_decline_is_bound_to_original_prompt_and_no(self):
        self.names.update({2:'Design Tool',3:'Confirm',31:'&No',32:'&Yes'})
        self.args['title']='Design Tool'
        with patch.object(api,'_design_no',return_value=31):
            reply=self.notice_menu('design_tool','File/Open...')
            self.assertFalse(reply['verified'])
            self.assertEqual(reply['notice']['code'],'design_new_session')
            self.assertTrue(self.child(reply['child'])['can_cancel'])
            with patch.object(api,'_design_no',return_value=None),self.assertRaises(RuntimeError):
                self.child(reply['child'],True)
            self.assertEqual(self.writes,[(15,245)])
            result=self.child(reply['child'],True)
            self.assertFalse(result['operation_verified'])
            self.assertEqual(result['effect'],'new_session_declined')
            self.assertEqual(self.writes,[(15,245),(31,245)])

    def test_design_tool_two_buttons_are_observation_only(self):
        reply=self.notice_menu('design_tool','File/Open...')
        self.assertFalse(reply['verified'])
        self.assertEqual(reply['notice']['code'],'design_tool_two_button')
        self.assertTrue(reply['notice']['manual_only'])
        self.assertFalse(self.child(reply['child'])['can_cancel'])
        with self.assertRaises(RuntimeError):self.child(reply['child'],True)
        self.assertEqual(self.writes,[(15,245)])

    def test_design_tool_color_confirmation_never_touches_cancel_yes_no_or_checkbox(self):
        self.cls.update({3:'TDesignToolConfDlg',31:'TBitBtn',32:'TBitBtn',33:'TBitBtn',34:'TCheckBox'})
        self.names.update({3:'Confirm',31:'Cancel',32:'&No',33:'&Yes',34:'Restore component colors'})
        self.children[3]=[31,32,33,34]
        reply=self.notice_menu('design_tool','File/Open...')
        self.assertEqual(api.classify_notice(2,3)['code'],'design_tool_restore_colors')
        self.assertFalse(self.child(reply['child'])['can_cancel'])
        with self.assertRaises(RuntimeError):self.child(reply['child'],True)
        self.names[34]='Other'
        self.assertEqual(api.classify_notice(2,3)['code'],'unknown_notice')
        self.assertEqual(self.writes,[(15,245)])
        self.assertFalse(self.reads)

    def test_unrecognized_message_form_with_single_ok_is_manual(self):
        self.children[3]=[32]
        reply=self.action(15,execute=True)
        self.assertEqual(reply['notice']['code'],'unknown_notice')
        self.assertFalse(self.child(reply['child'])['can_cancel'])
        with self.assertRaises(RuntimeError):self.child(reply['child'],True)
        self.assertEqual(self.writes,[(15,245)])

    def test_unknown_native_notice_never_reads_edit_content(self):
        self.cls.update({3:'#32770',31:'Button',32:'Edit'})
        self.styles[32]=32
        original=api.ui.caption
        def caption(k,cls=False):
            self.assertFalse(k==32 and not cls)
            return original(k,cls)
        with patch.object(api.ui,'caption',side_effect=caption):
            reply=self.action(15,execute=True)
            self.assertEqual(reply['notice']['code'],'unknown_notice')
            with self.assertRaises(RuntimeError):self.child(reply['child'],True)
        self.assertEqual(self.writes,[(15,245)])

    def test_search_button_with_ellipsis_is_mapped(self):
        self.cls[2]='TComponentFinder'
        self.names[15]='Search...'
        self.ticket('find_component')
        self.assertTrue(next(item['auto'] for item in self.inventory()['features'] if item['control']==15))
        self.assertFalse(self.writes)

    def test_filter_result_modeless_and_no_other_owner(self):
        self.cls.update({3:'TResponse_form1',32:'TBitBtn',33:'TMemo',34:'TMemo',35:'TMemo'})
        self.children[3].extend([33,34,35])
        self.names.update({3:'Filter check',32:'Draw'})
        self.owners.update({3:4,2:4})
        self.ticket()
        click=self.post
        def modeless(k,msg):
            if k==15:
                self.writes.append((k,msg))
                self.tops.append(3)
                self.foreground=3
            else:
                self.disabled.add(2)
                click(k,msg)
        api.ui.post=modeless
        result=self.action(15,execute=True)
        self.assertEqual(result['effect'],'filter_check_opened')
        self.assertTrue(result['verified'])
        child=result['child']
        self.assertTrue(self.child(child)['can_cancel'])
        self.owners[3]=1
        with self.assertRaises(RuntimeError):self.child(child,True)
        self.owners[3]=4
        self.assertTrue(self.child(child,True)['verified'])

    def test_child_probe_does_not_cancel_or_commit(self):
        self.cls[3]='TAnalParametersDlg'
        self.cls[31]=self.cls[32]='TBitBtn'
        self.cls[2]='TNetlistEditor'
        self.children[2].remove(12)
        self.children[3].append(12)
        self.ticket('netlist_editor')
        self.post(15,245)
        api._CHILD['current']=(2,3,api.ops._fingerprint(3),'Analysis/Set Parameters...',31)
        child=dict(control=2,window=3,pid=42,title=self.names[3])
        self.assertEqual(self.child(child)['features'][0]['control'],12)
        probe=dict(child,feature='control:12')
        self.assertTrue(self.child(probe)['preview'])
        self.assertTrue(self.child(probe,True)['restored'])
        self.assertEqual(self.values[12],0)
        self.assertEqual(self.foreground,3)
        self.assertEqual(self.writes,[(15,245),(12,245),(12,245)])


if __name__ == '__main__':
    unittest.main()

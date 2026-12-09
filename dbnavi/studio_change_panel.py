"""Dedicated, opt-in local operator window for the synthetic change sandbox."""
from __future__ import annotations

import json
from pathlib import Path
import queue
import threading

from .core import NaviError
from .llm import DEFAULT_ENDPOINT
from .studio_client import public_error


def launch(controller):
    try:
        import tkinter as tk
        from tkinter import ttk
        root=tk.Tk()
    except (ImportError,RuntimeError):
        raise NaviError('SOURCE_UNAVAILABLE','Studio requires Tkinter and a display') from None
    except Exception as exc:
        if type(exc).__name__=='TclError':
            raise NaviError('SOURCE_UNAVAILABLE','Studio requires a desktop display') from None
        raise
    ChangeWindow(root,controller,tk,ttk)
    root.mainloop()
    return 0


class ChangeWindow:
    def __init__(self,root,controller,tk,ttk):
        self.root,self.controller,self.tk,self.ttk=root,controller,tk,ttk
        self.busy=False
        self.closed=False
        self.poll_id=None
        self.events=queue.Queue()
        self.pending_callback=None
        self.pending_error=None
        self.vars={name:tk.StringVar(master=root,value=value) for name,value in (
            ('id','1'),('old','12000'),('new','15000'),
            ('question',''),('endpoint',DEFAULT_ENDPOINT),('model',''))}
        self.consent=tk.BooleanVar(master=root,value=False)
        self.message=tk.StringVar(master=root,value='Create an unregistered candidate or open a saved draft.')
        self.summary=tk.StringVar(master=root,value='No registered plan.')
        self.preview_message=tk.StringVar(master=root,value='No verified previous values.')
        root.title('DBNavi Studio — Synthetic change operator')
        root.geometry('1130x800')
        root.minsize(930,650)
        root.protocol('WM_DELETE_WINDOW',self.close)
        self._build()
        for var in self.vars.values():
            var.trace_add('write',self._changed)
        self.consent.trace_add('write',lambda *_:self.controls())
        self.render()

    def _build(self):
        tk,ttk=self.tk,self.ttk
        self.root.columnconfigure(0,weight=1)
        self.root.rowconfigure(1,weight=1)
        banner=tk.Frame(self.root,bg='#182b42',padx=16,pady=12)
        banner.grid(row=0,column=0,sticky='ew')
        tk.Label(banner,text='DBNavi Studio | Governed change',bg='#182b42',fg='white',
                 font=('TkDefaultFont',16,'bold')).pack(side='left')
        tk.Label(banner,text='SYNTHETIC ONLY | '+('APPLY ENABLED' if self.controller.enabled else 'REVIEW ONLY'),
                 bg='#182b42',fg='#f2c991').pack(side='right')
        main=ttk.Panedwindow(self.root,orient='horizontal')
        main.grid(row=1,column=0,sticky='nsew',padx=12,pady=10)
        left=ttk.Frame(main,padding=(4,4,10,4),width=320)
        right=ttk.Frame(main,padding=6)
        main.add(left,weight=0)
        main.add(right,weight=1)
        right.columnconfigure(0,weight=1)
        right.rowconfigure(0,weight=1)
        self.tabs=ttk.Notebook(right)
        self.tabs.grid(row=0,column=0,sticky='nsew')
        self.change_tab=ttk.Frame(self.tabs,padding=6)
        self.tabs.add(self.change_tab,text='Current change')
        from .studio_history_panel import ChangeHistoryPanel
        self.history=ChangeHistoryPanel(self,self.tabs)
        self.tabs.add(self.history.frame,text='History and evidence')
        right=self.change_tab
        left.columnconfigure(0,weight=1)
        ttk.Label(left,text='Single-row amount change',font=('TkDefaultFont',12,'bold')).grid(row=0,column=0,sticky='w')
        ttk.Label(left,text='write_items · id primary key · explicit signed int64 values',wraplength=290).grid(row=1,column=0,sticky='ew',pady=(4,10))
        self.entries=[]
        form=ttk.Frame(left)
        form.grid(row=2,column=0,sticky='ew')
        form.columnconfigure(1,weight=1)
        for i,(name,label) in enumerate((('id','Primary key id'),('old','Expected old amount'),('new','New amount'))):
            ttk.Label(form,text=label).grid(row=i,column=0,sticky='w',pady=4,padx=(0,8))
            entry=ttk.Entry(form,textvariable=self.vars[name])
            entry.grid(row=i,column=1,sticky='ew',pady=4)
            self.entries.append(entry)
        self.manual_button=ttk.Button(left,text='Validate manual candidate',command=self.manual)
        self.manual_button.grid(row=3,column=0,sticky='ew',pady=(6,14))
        ttk.Separator(left).grid(row=4,column=0,sticky='ew',pady=4)
        ttk.Label(left,text='Optional local AI candidate',font=('TkDefaultFont',11,'bold')).grid(row=5,column=0,sticky='w',pady=6)
        ai=ttk.Frame(left)
        ai.grid(row=6,column=0,sticky='ew')
        ai.columnconfigure(0,weight=1)
        for i,(name,label) in enumerate((('endpoint','Local endpoint'),('model','Model name'),('question','Question with id, old and new amount'))):
            ttk.Label(ai,text=label).grid(row=i*2,column=0,sticky='w',pady=(3,0))
            entry=ttk.Entry(ai,textvariable=self.vars[name])
            entry.grid(row=i*2+1,column=0,sticky='ew',pady=(2,4))
            self.entries.append(entry)
        self.consent_box=ttk.Checkbutton(left,text='Authorize question + selected metadata transfer',variable=self.consent)
        self.consent_box.grid(row=7,column=0,sticky='w',pady=4)
        self.ai_button=ttk.Button(left,text='Generate AI candidate',command=self.propose)
        self.ai_button.grid(row=8,column=0,sticky='ew',pady=3)
        ttk.Label(left,text='No model row access, approval or execution. Verify local model forwarding/logging separately.',wraplength=290).grid(row=9,column=0,sticky='ew',pady=(2,12))
        self.register_button=ttk.Button(left,text='Review and register / save draft',command=self.register)
        self.register_button.grid(row=10,column=0,sticky='ew',pady=3)
        self.load_button=ttk.Button(left,text='Open registered draft…',command=self.load)
        self.load_button.grid(row=11,column=0,sticky='ew',pady=3)
        self.clear_button=ttk.Button(left,text='Clear workspace',command=self.clear)
        self.clear_button.grid(row=12,column=0,sticky='ew',pady=3)
        ttk.Label(left,text='The draft file contains old/new values. Save privately, never commit to Git. Local review is not authenticated independent approval.',wraplength=290).grid(row=13,column=0,sticky='ew',pady=10)

        right.columnconfigure(0,weight=1)
        right.rowconfigure(4,weight=1)
        ttk.Label(right,textvariable=self.summary,font=('TkDefaultFont',11,'bold'),wraplength=720).grid(row=0,column=0,sticky='ew')
        ttk.Label(right,textvariable=self.preview_message,wraplength=720).grid(row=1,column=0,sticky='ew',pady=(5,4))
        self.values=ttk.Treeview(right,columns=('column','before','after'),show='headings',height=2)
        for col,title,width in (('column','Column',100),('before','Actual verified before',180),('after','Proposed after',180)):
            self.values.heading(col,text=title)
            self.values.column(col,width=width)
        self.values.grid(row=2,column=0,sticky='ew',pady=(0,6))
        ttk.Label(right,text='Exact candidate / registered draft / latest status').grid(row=3,column=0,sticky='w')
        holder=ttk.Frame(right)
        holder.grid(row=4,column=0,sticky='nsew')
        holder.columnconfigure(0,weight=1);holder.rowconfigure(0,weight=1)
        self.detail=tk.Text(holder,wrap='none',state='disabled',font=('TkFixedFont',10))
        self.detail.grid(row=0,column=0,sticky='nsew')
        sy=ttk.Scrollbar(holder,orient='vertical',command=self.detail.yview)
        sx=ttk.Scrollbar(holder,orient='horizontal',command=self.detail.xview)
        sy.grid(row=0,column=1,sticky='ns');sx.grid(row=1,column=0,sticky='ew')
        self.detail.configure(yscrollcommand=sy.set,xscrollcommand=sx.set)
        bar=ttk.Frame(right)
        bar.grid(row=5,column=0,sticky='ew',pady=(8,4))
        self.preview_button=ttk.Button(bar,text='Verify before values',command=lambda:self.submit(self.controller.preview))
        self.request_button=ttk.Button(bar,text='Request approval',command=lambda:self.submit(self.controller.request_approval))
        self.review_button=ttk.Button(bar,text='Review / decide',command=lambda:self.submit(lambda:self.controller.decide(self.ask_review)))
        self.refresh_button=ttk.Button(bar,text='Refresh status',command=lambda:self.submit(self.controller.refresh))
        for button in (self.preview_button,self.request_button,self.review_button,self.refresh_button):
            button.pack(side='left',padx=(0,5))
        finish=ttk.Frame(right)
        finish.grid(row=6,column=0,sticky='ew')
        self.apply_button=ttk.Button(finish,text='Final apply confirmation',command=lambda:self.submit(lambda:self.controller.apply(self.ask_apply)))
        self.reconcile_button=ttk.Button(finish,text='Check commit receipt',command=lambda:self.submit(self.controller.reconcile))
        self.apply_button.pack(side='left',padx=(0,5));self.reconcile_button.pack(side='left')
        ttk.Label(self.root,textvariable=self.message,wraplength=1080,padding=(12,6)).grid(row=2,column=0,sticky='ew')

    def _changed(self,*_):
        if self.busy or self.closed or self.controller.draft is not None:
            return
        self.controller.clear()
        self.consent.set(False)
        self.render()

    def controls(self):
        if self.closed:
            return
        c=self.controller
        active=not self.busy
        empty=c.draft is None
        report=c.report or {}
        status=report.get('apply') or {}
        review=status.get('review_state')
        applied=status.get('apply_state')
        for entry in self.entries:
            entry.configure(state='normal' if active and empty else 'disabled')
        self.consent_box.configure(state='normal' if active and empty else 'disabled')
        for button,enabled in (
            (self.manual_button,empty),
            (self.ai_button,empty and self.consent.get()),
            (self.register_button,empty and c._request is not None),
            (self.load_button,empty),
            (self.clear_button,True),
            (self.preview_button,review=='DRAFT' and applied=='READY'),
            (self.request_button,review=='PREVIEWED' and applied=='READY'),
            (self.review_button,review=='APPROVAL_PENDING' and applied=='READY'),
            (self.refresh_button,not empty),
            (self.apply_button,c.enabled and review=='APPROVED' and applied=='READY'),
            (self.reconcile_button,not empty and status.get('attempt_id') is not None)):
            button.configure(state='normal' if active and enabled else 'disabled')
        self.history.controls()

    def render(self):
        c=self.controller
        self.detail.configure(state='normal')
        self.detail.delete('1.0','end')
        if c.report is not None:
            self.detail.insert('1.0',json.dumps(c.report,ensure_ascii=True,indent=2))
        elif c.candidate_text:
            self.detail.insert('1.0',c.candidate_text)
        self.detail.configure(state='disabled')
        self.detail.yview_moveto(0)
        rows=self.values.get_children()
        if rows:self.values.delete(*rows)
        report=c.report or {}
        status=report.get('apply') or {}
        review=report.get('review') or {}
        if status:
            self.summary.set('Review: '+status['review_state']+'  |  Apply: '+status['apply_state']+
                             '  |  Outcome: '+str(status['outcome_code'] or '—'))
        else:
            self.summary.set('Saved plan — refresh status' if c.draft is not None else 'Unregistered candidate' if c.candidate_text else 'No registered plan.')
        p=review.get('preview')
        if review.get('row_state_verified') is True and p is not None:
            for change in p['changes']:
                self.values.insert('','end',values=(change['column'],json.dumps(change['before']['value'],ensure_ascii=True),
                                                      json.dumps(change['after']['value'],ensure_ascii=True)))
            self.preview_message.set('Verified direct target rows: '+str(p['matched_row_count'])+
                ' · observed at '+str(review['last_verified_at'])+' · not a locked snapshot')
        elif status:
            self.preview_message.set('No fresh previous-value preview in this response. Historical state only; apply rechecks under lock.')
        else:
            self.preview_message.set('No verified previous values.')
        self.controls()

    def submit(self,work,*,callback=None,error_callback=None,history_action=False,
               message='Working on the configured synthetic source…'):
        if self.busy or self.closed:
            return
        if not history_action:
            self.history.reset()
        self.pending_callback=callback
        self.pending_error=error_callback
        self.busy=True
        self.message.set(message)
        self.controls()
        def worker():
            try:
                result=work()
                self.events.put(('result',True,result))
            except Exception as exc:
                self.events.put(('result',False,public_error(exc)))
        threading.Thread(target=worker,daemon=True).start()
        self.poll_id=self.root.after(40,self.poll)

    def poll(self):
        self.poll_id=None
        if self.closed:return
        try:
            item=self.events.get_nowait()
        except queue.Empty:
            self.poll_id=self.root.after(40,self.poll)
            return
        if item[0]=='decision':
            _,title,body,options,response=item
            try:
                answer=self.dialog(title,body,options)
            except Exception:
                answer='CANCEL'
            response.put(answer)
            self.poll_id=self.root.after(40,self.poll)
            return
        self.busy=False
        callback,self.pending_callback=self.pending_callback,None
        error_callback,self.pending_error=self.pending_error,None
        self.render()
        try:
            if item[1]:
                if callback is not None:
                    callback(item[2])
                    self.message.set('History operation finished. Inspect its stored metadata or evidence result.')
                else:
                    self.message.set('Operation finished. Inspect the exact plan and latest state; no automatic follow-up.')
            else:
                if error_callback is not None:
                    error_callback(item[2])
                self.message.set(item[2]+' — refresh before any further action.')
        except Exception as exc:
            self.history.reset()
            self.message.set(public_error(exc))
        finally:
            self.controls()

    def dialog(self,title,body,options):
        """Modal read-only exact JSON. Only an explicit button returns a decision."""
        top=self.tk.Toplevel(self.root)
        top.title(title)
        top.transient(self.root)
        top.geometry('760x620')
        top.columnconfigure(0,weight=1)
        top.rowconfigure(1,weight=1)
        self.ttk.Label(top,text=title+' · synthetic data only',padding=8).grid(row=0,column=0,sticky='ew')
        frame=self.ttk.Frame(top)
        frame.grid(row=1,column=0,sticky='nsew',padx=8)
        frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
        text=self.tk.Text(frame,wrap='word',font=('TkFixedFont',10))
        text.grid(row=0,column=0,sticky='nsew')
        scrollbar=self.ttk.Scrollbar(frame,orient='vertical',command=text.yview)
        scrollbar.grid(row=0,column=1,sticky='ns')
        text.configure(yscrollcommand=scrollbar.set)
        text.insert('1.0',body)
        text.configure(state='disabled')
        answer=['CANCEL']
        def choose(value):
            answer[0]=value
            top.destroy()
        buttons=self.ttk.Frame(top,padding=8)
        buttons.grid(row=2,column=0,sticky='ew')
        for option in (*options,'CANCEL'):
            self.ttk.Button(buttons,text=option,command=lambda v=option:choose(v)).pack(side='left',padx=(0,8))
        top.protocol('WM_DELETE_WINDOW',lambda:choose('CANCEL'))
        top.bind('<Escape>',lambda _:choose('CANCEL'))
        top.grab_set()
        self.root.wait_window(top)
        return answer[0]

    def _worker_decision(self,title,body,options):
        response=queue.Queue(maxsize=1)
        self.events.put(('decision',title,body,options,response))
        return response.get()

    def ask_review(self,body):
        return self._worker_decision('Local approval or rejection — no execution',body,('APPROVE','REJECT'))

    def ask_apply(self,body):
        return self._worker_decision('Final confirmation — commit exactly one UPDATE',body,('APPLY',))

    def manual(self):
        if self.busy or self.controller.draft is not None:return
        args=tuple(self.vars[k].get() for k in ('id','old','new'))
        self.submit(lambda:self.controller.manual(*args))

    def propose(self):
        if self.busy or self.controller.draft is not None or not self.consent.get():return
        args=tuple(self.vars[k].get() for k in ('question','endpoint','model'))
        self.consent.set(False)
        self.submit(lambda:self.controller.propose(*args,consent=True))

    def register(self):
        if self.busy or self.controller._request is None:return
        from tkinter import filedialog
        shown=self.detail.get('1.0','end-1c')
        if shown!=self.controller.candidate_text:
            self.message.set('Candidate display changed. Generate a fresh candidate.')
            return
        if self.dialog('Register exact candidate — no approval or execution',shown,('REGISTER',))!='REGISTER':
            return
        path=filedialog.asksaveasfilename(parent=self.root,title='Save new private draft file',
                                           defaultextension='.json',filetypes=[('JSON draft','*.json')])
        if path:self.submit(lambda:self.controller.register(shown,Path(path),confirmed=True))

    def load(self):
        if self.busy or self.controller.draft is not None:return
        from tkinter import filedialog
        path=filedialog.askopenfilename(parent=self.root,title='Open original registered draft',
                                         filetypes=[('JSON draft','*.json'),('All files','*')])
        if path:self.submit(lambda:self.controller.load(Path(path)))

    def clear(self):
        if self.busy:return
        from tkinter import messagebox
        if not messagebox.askyesno('Clear workspace?','Discard the local display? Saved drafts and registry states remain unchanged.',parent=self.root):
            return
        self.controller.clear()
        self.history.reset()
        self.consent.set(False)
        self.render()
        self.message.set('Workspace cleared. No source change.')

    def close(self):
        if self.busy:
            self.message.set('Complete or cancel the active decision/operation before closing.')
            return
        self.closed=True
        if self.poll_id is not None:self.root.after_cancel(self.poll_id)
        self.history.dispose()
        self.controller.clear()
        self.root.destroy()

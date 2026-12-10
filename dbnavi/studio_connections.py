"""Local profile manager with one active, disposable read-only workspace."""
from __future__ import annotations

import queue
import threading
from pathlib import Path

from .core import NaviError
from .studio import StudioApp
from .studio_client import display_text,public_error
from .studio_profiles import validate_config,probe_profile
from .studio_layout import FlowRow, configure_tree_style, fit_window, pixels, wrap_label
from .studio_scroll import ScrollArea

FIELDS=('name','engine','allow_tables','db','jdbc_url','user','schema','wire_jar','driver_jar','java_executable','audit_db')
SUPPORTED_ENGINES=('sqlite','jdbc')
SQLITE_SCOPE_TEXT=('This portable preview supports SQLite only. Existing JDBC profiles are preserved. '
                   'Use New for a SQLite profile or source Studio for JDBC.')
FILE_PICKER_ERROR='File selection failed. Choose an existing file that you can access.'


def _supported_engines(value):
    if type(value) is not tuple or value not in (SUPPORTED_ENGINES,('sqlite',)):
        raise NaviError('INVALID_ARGUMENT','Invalid Studio engine scope')
    return value


def launch_manager(store,*,enable_explain=False,supported_engines=SUPPORTED_ENGINES):
    supported_engines=_supported_engines(supported_engines)
    try:
        import tkinter as tk
        from tkinter import ttk
        root=tk.Tk()
    except (ImportError,RuntimeError):
        raise NaviError('SOURCE_UNAVAILABLE','Studio requires Tkinter and a desktop display') from None
    except Exception as exc:
        # Tk display errors can contain local environment information.
        if type(exc).__name__=='TclError':
            raise NaviError('SOURCE_UNAVAILABLE','Studio requires a desktop display') from None
        raise
    ProfileManager(root,store,tk,ttk,enable_explain=enable_explain,supported_engines=supported_engines)
    root.mainloop()
    return 0


class ProfileManager:
    def __init__(self,root,store,tk,ttk,*,enable_explain=False,supported_engines=SUPPORTED_ENGINES):
        self.supported_engines=_supported_engines(supported_engines)
        self.root,self.store,self.tk,self.ttk=root,store,tk,ttk
        self.enable_explain=enable_explain is True
        self.selected=None
        self.records={}
        self.workspace=None
        self.busy=False
        self.closed=False
        self.completions=queue.Queue()
        self.poll_id=None
        self.variables={name:tk.StringVar(master=root) for name in FIELDS}
        self.status=tk.StringVar(master=root,value='Select a saved profile or create a new one.')
        self.entries={}
        self.pick_buttons={}
        root.title('DBNavi Studio — Connection Manager')
        fit_window(root,preferred=(980,740),minimum=(820,660))
        root.protocol('WM_DELETE_WINDOW',self.close)
        self._build()
        self.reload()
        self.new()
        self.entries['name'].focus_set()

    def _build(self):
        tk,ttk=self.tk,self.ttk
        tree_style=configure_tree_style(self.root,ttk)
        self.root.columnconfigure(0,weight=1)
        self.root.rowconfigure(1,weight=1)
        header=tk.Frame(self.root,bg='#182b42',padx=16,pady=12)
        header.grid(row=0,column=0,sticky='ew')
        tk.Label(header,text='DBNavi Studio | Connections',bg='#182b42',fg='white',
                 font=('TkDefaultFont',16,'bold')).pack(side='left')
        tk.Label(header,text='SQLITE READ ONLY' if self.supported_engines==('sqlite',) else 'READ ONLY',
                 bg='#182b42',fg='#bbd5ed').pack(side='right')
        main=ttk.Frame(self.root,padding=12)
        main.grid(row=1,column=0,sticky='nsew')
        main.columnconfigure(1,weight=1)
        main.rowconfigure(0,weight=1)
        left=ttk.Frame(main,padding=(0,0,14,0))
        left.grid(row=0,column=0,sticky='nsew')
        left.columnconfigure(0,weight=1)
        left.rowconfigure(1,weight=1)
        ttk.Label(left,text='Saved profiles').grid(row=0,column=0,sticky='w',pady=(0,6))
        self.listbox=ttk.Treeview(left,columns=('name','engine'),show='headings',selectmode='browse',
                                height=12,style=tree_style)
        for key,label,width in [('name','Name',165),('engine','Engine',95)]:
            self.listbox.heading(key,text=label)
            self.listbox.column(key,width=pixels(self.root,width),stretch=False)
        self.listbox.grid(row=1,column=0,sticky='nsew')
        scroll=ttk.Scrollbar(left,orient='vertical',command=self.listbox.yview)
        scroll.grid(row=1,column=1,sticky='ns')
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.bind('<<TreeviewSelect>>',self._select)
        buttons=ttk.Frame(left)
        buttons.grid(row=2,column=0,columnspan=2,sticky='ew',pady=8)
        self.new_button=ttk.Button(buttons,text='New',command=self.new)
        self.reload_button=ttk.Button(buttons,text='Reload',command=self.reload)
        self._profile_flow=FlowRow(buttons,(self.new_button,self.reload_button),gap=6)

        self.form_scroll=ScrollArea(main,tk,ttk,min_width=pixels(self.root,440))
        self.form_scroll.frame.grid(row=0,column=1,sticky='nsew')
        form=self.form_scroll.content
        form.columnconfigure(1,weight=1)
        labels={'name':'Profile name','engine':'Engine','allow_tables':'Allowed tables',
                'db':'SQLite file','jdbc_url':'JDBC URL (loopback)','user':'Reader user',
                'schema':'Schema','wire_jar':'DBNavi wire JAR','driver_jar':'PostgreSQL driver JAR',
                'java_executable':'Java executable (optional)','audit_db':'Audit DB (optional)'}
        for row,name in enumerate(FIELDS):
            ttk.Label(form,text=labels[name]).grid(row=row,column=0,sticky='w',padx=(0,10),pady=5)
            if name=='engine':
                entry=ttk.Combobox(form,values=self.supported_engines,state='readonly',textvariable=self.variables[name])
                entry.bind('<<ComboboxSelected>>',lambda _:self._controls())
            else:
                entry=ttk.Entry(form,textvariable=self.variables[name])
            entry.grid(row=row,column=1,sticky='ew',pady=5)
            self.entries[name]=entry
            if name in ('db','wire_jar','driver_jar','java_executable','audit_db'):
                btn=ttk.Button(form,text='Browse',command=lambda n=name:self._browse(n))
                btn.grid(row=row,column=2,padx=(6,0))
                self.pick_buttons[name]=btn
        note=('Use explicit lowercase table names separated by commas. '
              + (SQLITE_SCOPE_TEXT+' ' if self.supported_engines==('sqlite',) else
                 'JDBC uses local PostgreSQL and an external Java 21+ installation. '
                 'Choose java.exe, or leave it blank to use Java on PATH. ')
              +
              ('On Windows, ASCII paths for Java and JARs avoid Java code-page limitations. '
               if self.supported_engines!=('sqlite',) else '') +
              'Passwords are requested for each test/open, never saved. '
              'Optional Audit DB enables History and statistics; shared files may include other sessions. '
              'Save settings before testing or opening.')
        note_label=ttk.Label(form,text=note,wraplength=pixels(self.root,520),justify='left')
        note_label.grid(row=len(FIELDS),column=0,columnspan=3,sticky='ew',pady=(10,12))
        bar=ttk.Frame(form)
        bar.grid(row=len(FIELDS)+1,column=0,columnspan=3,sticky='ew')
        self.save_button=ttk.Button(bar,text='Save profile',command=self.save)
        self.delete_button=ttk.Button(bar,text='Delete',command=self.delete)
        self.test_button=ttk.Button(bar,text='Test connection',command=lambda:self.start(False))
        self.open_button=ttk.Button(bar,text='Open workspace',command=lambda:self.start(True))
        self._action_flow=FlowRow(bar,(self.save_button,self.delete_button,self.test_button,self.open_button),
                                 gap=7)
        status_label=ttk.Label(self.root,textvariable=self.status,anchor='w',padding=(12,8),
                               wraplength=pixels(self.root,900))
        status_label.grid(row=2,column=0,sticky='ew')
        self._layout_wraps=[wrap_label(label,padding=0) for label in (note_label,status_label)]
        self.form_scroll.bind_focus()

    def _controls(self):
        blocked=self.busy or self.workspace is not None or self.closed
        engine=self.variables['engine'].get()
        supported=self._scope_allowed()
        saved_unsupported=self.selected is not None and self.selected.config['engine'] not in self.supported_engines
        for name,entry in self.entries.items():
            active=name in ('name','engine','allow_tables','audit_db') or (name=='db' if engine=='sqlite' else name!='db')
            allowed=(not saved_unsupported) if name=='engine' else supported
            entry.configure(state=('readonly' if name=='engine' else 'normal') if active and allowed and not blocked else 'disabled')
        for name,button in self.pick_buttons.items():
            active=name=='audit_db' or ((name=='db')==(engine=='sqlite'))
            button.configure(state='normal' if not blocked and active and supported else 'disabled')
        self.listbox.configure(selectmode='none' if blocked else 'browse')
        for button in (self.new_button,self.reload_button):
            button.configure(state='disabled' if blocked else 'normal')
        self.save_button.configure(state='normal' if not blocked and supported else 'disabled')
        for button in (self.delete_button,self.test_button,self.open_button):
            button.configure(state='normal' if not blocked and supported and self.selected is not None else 'disabled')

    def _scope_allowed(self):
        return (self.variables['engine'].get() in self.supported_engines
                and (self.selected is None or self.selected.config['engine'] in self.supported_engines))

    def _scope_rejected(self):
        if self._scope_allowed():
            return False
        self.status.set(SQLITE_SCOPE_TEXT if self.supported_engines==('sqlite',)
                        else 'Choose a supported connection engine.')
        self._controls()
        return True

    def _browse_allowed(self,name):
        if (type(name) is not str or name not in ('db','wire_jar','driver_jar','java_executable','audit_db')
                or self.busy or self.closed or self.workspace is not None or not self._scope_allowed()):
            return False
        engine=self.variables['engine'].get()
        return name=='audit_db' or (name=='db' if engine=='sqlite' else name in ('wire_jar','driver_jar','java_executable'))

    def _browse(self,name):
        if not self._browse_allowed(name):
            return False
        selected,scope=self.selected,self.supported_engines
        values=tuple(self.variables[field].get() for field in FIELDS)

        def unchanged():
            return (self._browse_allowed(name) and self.selected is selected and self.supported_engines==scope
                    and tuple(self.variables[field].get() for field in FIELDS)==values)

        from tkinter import filedialog
        try:
            path=filedialog.askopenfilename(parent=self.root,title='Choose existing file',
                    filetypes=[('JAR files','*.jar'),('All files','*')] if name in ('wire_jar','driver_jar') else [('All files','*')])
            # Native pickers run a modal event loop. A returned path belongs only
            # to the form and selected profile that originally opened it.
            if not unchanged() or not path:
                return False
            value=str(Path(path).resolve())
            if not unchanged():
                return False
            self.variables[name].set(value)
        except Exception:
            if unchanged():
                self.status.set(FILE_PICKER_ERROR)
            return False
        return True

    def reload(self):
        if self.busy or self.workspace is not None:
            return
        try:
            rows=self.store.list()
            self.records={p.profile_id:p for p in rows}
            children=self.listbox.get_children()
            if children:self.listbox.delete(*children)
            for p in rows:
                self.listbox.insert('','end',iid=p.profile_id,
                                    values=(display_text(p.config['name'],80),p.config['engine']))
            self.new()
            self.status.set(str(len(rows))+' saved profiles. Select one or create a new profile.')
        except Exception as exc:
            # A stale list must not remain usable when storage cannot be read.
            self.records={}
            children=self.listbox.get_children()
            if children:self.listbox.delete(*children)
            self.selected=None
            self.status.set(public_error(exc))
            self._controls()

    def new(self):
        if self.busy or self.workspace is not None:
            return
        self.selected=None
        for name,value in self.variables.items():
            value.set('')
        self.variables['engine'].set('sqlite')
        self.variables['jdbc_url'].set('jdbc:postgresql://127.0.0.1:5432/dbnavi_test')
        self.variables['user'].set('dbnavi_reader')
        self.variables['schema'].set('dbnavi_demo')
        selection=self.listbox.selection()
        if selection:self.listbox.selection_remove(*selection)
        self.status.set('Enter settings for a new SQLite read-only connection.' if self.supported_engines==('sqlite',)
                        else 'Enter settings for a new read-only connection.')
        self._controls()

    def _load(self,p):
        self.selected=p
        for name,var in self.variables.items():
            var.set(p.config.get(name,'') if name!='allow_tables' else ','.join(p.config['allow_tables']))
        self.status.set('Saved profile selected. Save changes before opening.' if self._scope_allowed()
                        else SQLITE_SCOPE_TEXT)
        self._controls()

    def _select(self,_event=None):
        if self.busy or self.workspace is not None:
            return
        sel=self.listbox.selection()
        if sel:
            profile=self.records.get(sel[0])
            if profile is not None and profile!=self.selected:
                self._load(profile)

    def _config(self):
        v={n:var.get().strip() for n,var in self.variables.items()}
        common={'name':v['name'],'engine':v['engine'],
                'allow_tables':[x.strip() for x in v['allow_tables'].split(',')]}
        if v['audit_db']:
            common['audit_db']=v['audit_db']
        if v['engine']=='jdbc' and v['java_executable']:
            common['java_executable']=v['java_executable']
        extra=('db',) if v['engine']=='sqlite' else ('jdbc_url','user','schema','wire_jar','driver_jar')
        return validate_config({**common,**{name:v[name] for name in extra}})

    def save(self):
        if self.busy or self.workspace is not None or self.closed:
            return
        if self._scope_rejected():
            return
        try:
            p=self.store.save(self._config(),self.selected)
            self.reload()
            if p.profile_id in self.records:
                self.listbox.selection_set(p.profile_id)
                self._load(self.records[p.profile_id])
                self.status.set('Profile saved. No password or source data was saved.')
        except Exception as exc:
            self.status.set(public_error(exc))

    def delete(self):
        if self.busy or self.workspace is not None or self.selected is None or self.closed:
            return
        if self._scope_rejected():
            return
        from tkinter import messagebox
        if not messagebox.askyesno('Delete profile?','Delete the saved connection settings only? The source database is not changed.',parent=self.root):
            return
        try:
            self.store.delete(self.selected)
            self.reload()
            self.status.set('Profile deleted. Source database unchanged.')
        except Exception as exc:
            self.status.set(public_error(exc))

    def start(self,open_workspace):
        if self.busy or self.workspace is not None or self.selected is None or self.closed:
            return
        if self._scope_rejected():
            return
        try:
            p=self.selected
            if self._config()!=p.config:
                self.status.set('Save edited settings before testing or opening.')
                return
            self.store.current(p)
            password=None
            if p.config['engine']=='jdbc':
                from tkinter import simpledialog
                password=simpledialog.askstring('PostgreSQL password','Enter the configured read-only user password.',
                                               show='*',parent=self.root)
                if password is None:
                    self.status.set('Connection cancelled.')
                    return
                if not password:
                    self.status.set('Enter a nonempty password.')
                    return
            self.busy=True
            self._controls()
            self.status.set('Checking read capabilities and visible tables…')
            # Worker owns only the captured saved settings. No Tk calls.
            def worker():
                try:
                    client=probe_profile(self.store,p,password,enable_explain=self.enable_explain)
                    if open_workspace:
                        self.completions.put((True,client,p.config['name']))
                    else:
                        self.completions.put((True,(client.dialect,len(client.objects)),None))
                except Exception as exc:
                    self.completions.put((False,public_error(exc),None))
            threading.Thread(target=worker,daemon=True).start()
            self.poll_id=self.root.after(40,self._poll)
        except Exception as exc:
            self.status.set(public_error(exc))
            self.busy=False
            self._controls()

    def _poll(self):
        self.poll_id=None
        if self.closed:
            return
        try:
            ok,value,name=self.completions.get_nowait()
        except queue.Empty:
            self.poll_id=self.root.after(40,self._poll)
            return
        self.busy=False
        try:
            if not ok:
                self.status.set(value)
            elif name is None:
                self.status.set('Connection test passed: '+value[0]+' · '+str(value[1])+' visible tables.')
            else:
                # A fresh workspace never inherits another source's SQL,
                # parameter variables, undo stack, metadata or result rows.
                top=self.tk.Toplevel(self.root)
                try:
                    self.workspace=StudioApp(top,value,self.tk,self.ttk,
                                             on_close=self._disconnected,profile_name=name)
                except Exception:
                    top.destroy()
                    raise
                self.root.withdraw()
                self.status.set('Read-only workspace open.')
        except Exception as exc:
            self.workspace=None
            self.root.deiconify()
            self.status.set(public_error(exc))
        finally:
            self._controls()

    def _disconnected(self):
        self.workspace=None
        self.root.deiconify()
        self.root.lift()
        self.status.set('Disconnected. Select a saved profile for a new workspace.')
        self._controls()

    def close(self):
        if self.busy or self.workspace is not None:
            self.status.set('Disconnect or let the bounded connection check finish before closing.')
            return
        self.closed=True
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
        self.root.destroy()

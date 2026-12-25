from __future__ import annotations
import ctypes, logging, os, threading, tkinter as tk, sys
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
from pathlib import Path
from difflib import SequenceMatcher
from .core import load_settings, save_settings, WindowsProxyController, SpeechListener, set_autostart, speak_local
from .i18n import translate

BG="#0d0c19"; SIDEBAR="#141325"; CARD="#19182b"; EDGE="#25243b"; CARD_HI="#211f37"
TEXT="#f4f2ff"; MUTED="#9896ae"; FAINT="#6c6a82"; PURPLE="#6f63ff"; PURPLE_DARK="#29264c"
GREEN="#37d18c"; RED="#f15c78"; CYAN="#34c5d7"; PINK="#df58a7"; ORANGE="#eba64c"

def asset(name): return Path(__file__).resolve().parent/"assets"/name

class Assistant:
    def __init__(self,root):
        self.root=root; self.s=load_settings(); self.proxy=WindowsProxyController(self.s); self.speech=None; self.tray=None; self.history=[]; self.closing=False
        root.title(self._t("Voice VPN Assistant")); root.geometry("1120x740"); root.minsize(940,640); root.configure(bg=BG); root.protocol("WM_DELETE_WINDOW",self.hide)
        try: root.iconbitmap(str(asset("app_icon.ico")))
        except Exception: logging.exception("App icon load failed")
        self._style(); self._build_shell(); self.show_page("overview"); self.refresh_status(); self._init_tray()
        if self.s.listen: self.start_listening()
        self.root.after(1600,self._poll)

    def _t(self,text): return translate(text,self.s.ui_language)

    def _style(self):
        st=ttk.Style(); st.theme_use("clam")
        st.configure("TCombobox",fieldbackground=CARD_HI,background=CARD_HI,foreground=TEXT,arrowcolor=TEXT,borderwidth=0)
        st.map("TCombobox",fieldbackground=[("readonly",CARD_HI)],foreground=[("readonly",TEXT)])
        st.configure("TScale",background=CARD,troughcolor=CARD_HI)
        st.configure("Vertical.TScrollbar",background=CARD_HI,troughcolor=BG,arrowcolor=MUTED,bordercolor=BG)

    def _build_shell(self):
        shell=tk.Frame(self.root,bg=BG); shell.pack(fill="both",expand=True)
        self.sidebar=tk.Frame(shell,bg=SIDEBAR,width=205); self.sidebar.pack(side="left",fill="y"); self.sidebar.pack_propagate(False)
        self.workspace=tk.Frame(shell,bg=BG); self.workspace.pack(side="left",fill="both",expand=True)
        self._build_sidebar(); self._build_topbar()
        self.page_area=tk.Frame(self.workspace,bg=BG); self.page_area.pack(fill="both",expand=True,padx=24,pady=(8,20))

    def _build_sidebar(self):
        brand=tk.Frame(self.sidebar,bg=SIDEBAR); brand.pack(fill="x",padx=17,pady=(20,27))
        try:
            from PIL import Image,ImageTk
            self.logo_img=ImageTk.PhotoImage(Image.open(asset("app_icon.png")).resize((32,32),Image.Resampling.LANCZOS))
            tk.Label(brand,image=self.logo_img,bg=SIDEBAR).pack(side="left",padx=(0,9))
        except Exception: tk.Label(brand,text="◈",font=("Segoe UI Symbol",20),fg=PURPLE,bg=SIDEBAR).pack(side="left",padx=(0,9))
        labels=tk.Frame(brand,bg=SIDEBAR); labels.pack(side="left",anchor="w")
        tk.Label(labels,text="Voice VPN",font=("Segoe UI",11,"bold"),fg=TEXT,bg=SIDEBAR).pack(anchor="w")
        tk.Label(labels,text="ASSISTANT",font=("Segoe UI",7,"bold"),fg=MUTED,bg=SIDEBAR).pack(anchor="w",pady=(1,0))
        tk.Label(self.sidebar,text=self._t("РАБОЧЕЕ"),font=("Segoe UI",8,"bold"),fg=FAINT,bg=SIDEBAR).pack(anchor="w",padx=18,pady=(0,8))
        self.side_buttons={}
        for key,label,glyph in [("overview","Обзор","⌂"),("commands","Команды","⌘"),("history","История","◷")]: self._side_item(key,label,glyph)
        tk.Label(self.sidebar,text=self._t("НАСТРОЙКИ"),font=("Segoe UI",8,"bold"),fg=FAINT,bg=SIDEBAR).pack(anchor="w",padx=18,pady=(24,8))
        for label,glyph in [("Голос и микрофон","◉"),("Прокси HAPP","⇄"),("Модель Vosk","▣")]: self._side_item("settings",label,glyph)
        tk.Frame(self.sidebar,bg=SIDEBAR).pack(fill="both",expand=True)
        foot=tk.Frame(self.sidebar,bg="#1a1930",highlightthickness=1,highlightbackground=EDGE); foot.pack(fill="x",padx=10,pady=12)
        tk.Label(foot,text="●",font=("Segoe UI",9),fg=GREEN,bg="#1a1930").pack(side="left",padx=(10,6),pady=10)
        tk.Label(foot,text=self._t("РАСПОЗНАВАНИЕ ЛОКАЛЬНО"),font=("Segoe UI",7,"bold"),fg="#c9c7dc",bg="#1a1930").pack(side="left",pady=10)

    def _side_item(self,key,label,glyph):
        b=tk.Button(self.sidebar,text=f"{glyph}   {self._t(label)}",command=lambda k=key:self.show_page(k),anchor="w",bg=SIDEBAR,fg=MUTED,activebackground=CARD_HI,activeforeground=TEXT,relief="flat",bd=0,padx=16,pady=10,font=("Segoe UI",10),cursor="hand2")
        b.pack(fill="x",padx=9,pady=1); self.side_buttons.setdefault(key,[]).append(b)

    def _build_topbar(self):
        bar=tk.Frame(self.workspace,bg=BG,height=56); bar.pack(fill="x",padx=24); bar.pack_propagate(False)
        self.top_buttons={}; nav=tk.Frame(bar,bg=BG); nav.pack(side="left",fill="y")
        for key,label in [("overview","Панель"),("commands","Команды"),("settings","Настройки")]:
            b=tk.Button(nav,text=self._t(label),command=lambda k=key:self.show_page(k),bg=BG,fg=MUTED,activebackground=BG,activeforeground=TEXT,relief="flat",bd=0,padx=14,font=("Segoe UI",10),cursor="hand2")
            b.pack(side="left",fill="y"); self.top_buttons[key]=b
        right=tk.Frame(bar,bg=BG); right.pack(side="right",pady=12)
        self.top_status=tk.Label(right,text="●  "+self._t("Проверка…"),font=("Segoe UI",9,"bold"),fg=GREEN,bg=CARD,padx=11,pady=6); self.top_status.pack(side="left",padx=(0,12))
        tk.Button(right,text="⚙",command=lambda:self.show_page("settings"),bg=BG,fg=MUTED,activebackground=BG,activeforeground=TEXT,relief="flat",font=("Segoe UI Symbol",13),cursor="hand2").pack(side="left")

    def show_page(self,page):
        self.page=page
        for child in self.page_area.winfo_children(): child.destroy()
        for key,button in self.top_buttons.items(): button.config(fg=TEXT if key==page else MUTED,underline=1 if key==page else 0)
        for key,buttons in self.side_buttons.items():
            for b in buttons: b.config(bg=PURPLE_DARK if key==page else SIDEBAR,fg=TEXT if key==page else MUTED)
        if page=="overview": self._overview()
        elif page=="commands": self._commands_page()
        elif page=="history": self._history_page()
        else: self._settings_page()
        self.refresh_status()

    def _heading(self,title,subtitle):
        top=tk.Frame(self.page_area,bg=BG); top.pack(fill="x",pady=(12,17))
        tk.Label(top,text=self._t(title),font=("Segoe UI",21,"bold"),fg=TEXT,bg=BG).pack(anchor="w")
        tk.Label(top,text=self._t(subtitle),font=("Segoe UI",9),fg=MUTED,bg=BG).pack(anchor="w",pady=(4,0))

    def _card(self,parent,title,subtitle,accent=PURPLE,icon="◇",height=None):
        card=tk.Frame(parent,bg=CARD,highlightthickness=1,highlightbackground=EDGE)
        if height: card.configure(height=height); card.pack_propagate(False)
        row=tk.Frame(card,bg=CARD); row.pack(fill="x",padx=17,pady=(16,8))
        tile=tk.Frame(row,bg="#24213d",width=38,height=38); tile.pack(side="left"); tile.pack_propagate(False)
        tk.Label(tile,text=icon,font=("Segoe UI Symbol",17),fg=accent,bg="#24213d").place(relx=.5,rely=.5,anchor="center")
        labels=tk.Frame(row,bg=CARD); labels.pack(side="left",fill="x",expand=True,padx=10)
        tk.Label(labels,text=self._t(title),font=("Segoe UI",11,"bold"),fg=TEXT,bg=CARD).pack(anchor="w")
        tk.Label(labels,text=self._t(subtitle),font=("Segoe UI",8),fg=MUTED,bg=CARD,wraplength=300,justify="left").pack(anchor="w",pady=(2,0))
        body=tk.Frame(card,bg=CARD); body.pack(fill="both",expand=True,padx=17,pady=(4,15))
        return card,body

    def _button(self,parent,text,fn,style="secondary"):
        palette={"primary":(PURPLE,TEXT,PURPLE),"success":("#173e35",GREEN,"#205548"),"danger":("#412232",RED,"#54283d"),"secondary":(CARD_HI,TEXT,"#302d4b"),"quiet":(CARD,TEXT,CARD_HI)}
        bg,fg,active=palette.get(style,palette["secondary"])
        return tk.Button(parent,text=self._t(text),command=fn,bg=bg,fg=fg,activebackground=active,activeforeground=TEXT,relief="flat",bd=0,padx=14,pady=9,font=("Segoe UI",9,"bold"),cursor="hand2")

    def _overview(self):
        self._heading("Все команды","Голосовое управление системным прокси HAPP")
        grid=tk.Frame(self.page_area,bg=BG); grid.pack(fill="both",expand=True)
        for c in range(2): grid.columnconfigure(c,weight=1,uniform="cards")
        pcard,pbody=self._card(grid,"Прокси HAPP","Системное подключение Windows",CYAN,"⇄",220); pcard.grid(row=0,column=0,sticky="nsew",padx=(0,8),pady=(0,9))
        self.vpn_label=tk.Label(pbody,text=self._t("Проверка…"),font=("Segoe UI",19,"bold"),fg=TEXT,bg=CARD); self.vpn_label.pack(anchor="w",pady=(3,0))
        self.client_label=tk.Label(pbody,text=self._t("Локальный HTTP endpoint не указан"),font=("Segoe UI",8),fg=MUTED,bg=CARD); self.client_label.pack(anchor="w",pady=(3,12))
        actions=tk.Frame(pbody,bg=CARD); actions.pack(anchor="w"); self._button(actions,"Через HAPP",self.connect,"primary").pack(side="left",padx=(0,7)); self._button(actions,"Напрямую",self.disconnect,"secondary").pack(side="left")
        vcard,vbody=self._card(grid,"Голосовой модуль","Vosk работает локально, аудио не отправляется",PINK,"◉",220); vcard.grid(row=0,column=1,sticky="nsew",padx=(8,0),pady=(0,9))
        self.voice_label=tk.Label(vbody,text=self._t("Прослушивание выключено"),font=("Segoe UI",13,"bold"),fg=TEXT,bg=CARD); self.voice_label.pack(anchor="w",pady=(3,5))
        self.mic_label=tk.Label(vbody,text=self._t("Микрофон не активен"),font=("Segoe UI",8),fg=MUTED,bg=CARD); self.mic_label.pack(anchor="w",pady=(0,12))
        self._button(vbody,"Включить прослушивание",self.toggle_listening,"primary").pack(anchor="w")
        qcard,qbody=self._card(grid,"Быстрые действия","Проверь статус или настрой прокси",GREEN,"⌁",205); qcard.grid(row=1,column=0,sticky="nsew",padx=(0,8),pady=(9,0))
        for label,fn in [("Сказать статус",self._speak_status),("Настроить прокси",lambda:self.show_page("settings"))]:
            line=tk.Frame(qbody,bg=CARD); line.pack(fill="x",pady=5); tk.Label(line,text=self._t(label),font=("Segoe UI",9),fg=TEXT,bg=CARD).pack(side="left"); self._button(line,"Выполнить",fn,"secondary").pack(side="right")
        hcard,hbody=self._card(grid,"Последние события","Команды и переключения",ORANGE,"◷",205); hcard.grid(row=1,column=1,sticky="nsew",padx=(8,0),pady=(9,0))
        self.history_box=tk.Listbox(hbody,bg=CARD,fg="#d0cde1",font=("Segoe UI",8),bd=0,highlightthickness=0,selectbackground=PURPLE_DARK,activestyle="none"); self.history_box.pack(fill="both",expand=True)
        for item in self.history[:6]: self.history_box.insert("end",self._format_history(item))
        grid.rowconfigure(0,weight=1); grid.rowconfigure(1,weight=1)

    def _commands_page(self):
        self._heading("Команды","Быстрое управление подключением и голосом")
        grid=tk.Frame(self.page_area,bg=BG); grid.pack(fill="both",expand=True)
        for c in range(2): grid.columnconfigure(c,weight=1,uniform="commands")
        cards=[("Через HAPP","Включить системный прокси HAPP",CYAN,"⇄",self.connect,"primary"),("Напрямую","Выключить системный прокси Windows",RED,"⊘",self.disconnect,"secondary"),("Голос","Переключить прослушивание",PINK,"◉",self.toggle_listening,"primary"),("Статус","Прочитать текущий режим вслух",GREEN,"◷",self._speak_status,"secondary")]
        for i,(title,desc,color,icon,fn,style) in enumerate(cards):
            card,body=self._card(grid,title,desc,color,icon,185); card.grid(row=i//2,column=i%2,sticky="nsew",padx=(0,8) if i%2==0 else (8,0),pady=8); self._button(body,"Выполнить",fn,style).pack(anchor="w",pady=(7,0))
        grid.rowconfigure(0,weight=1); grid.rowconfigure(1,weight=1)
        tk.Label(self.page_area,text=self._t("Фразы для распознавания меняются в настройках."),font=("Segoe UI",9),fg=MUTED,bg=BG).pack(anchor="w",pady=(11,0))

    def _history_page(self):
        self._heading("История","Распознанные фразы и переключения")
        card,body=self._card(self.page_area,"События","Журнал текущего запуска",ORANGE,"◷"); card.pack(fill="both",expand=True)
        self.history_box=tk.Listbox(body,bg=CARD,fg="#d0cde1",font=("Segoe UI",10),bd=0,highlightthickness=0,selectbackground=PURPLE_DARK,activestyle="none"); self.history_box.pack(fill="both",expand=True)
        for item in self.history: self.history_box.insert("end",self._format_history(item))

    def _field(self,parent,label,value):
        wrap=tk.Frame(parent,bg=CARD); wrap.pack(fill="x",pady=(8,2)); tk.Label(wrap,text=self._t(label),bg=CARD,fg=MUTED,font=("Segoe UI",8)).pack(anchor="w",pady=(0,4))
        e=tk.Entry(wrap,bg=CARD_HI,fg=TEXT,insertbackground=TEXT,relief="flat",font=("Segoe UI",9),highlightthickness=1,highlightbackground=EDGE,highlightcolor=PURPLE)
        e.insert(0,value); e.pack(fill="x",ipady=8); return e

    def _settings_page(self):
        self._heading("Настройки","Локальная речь, прокси HAPP и поведение приложения")
        outer=tk.Frame(self.page_area,bg=BG); outer.pack(fill="both",expand=True)
        canvas=tk.Canvas(outer,bg=BG,highlightthickness=0); canvas.pack(side="left",fill="both",expand=True)
        scroll=ttk.Scrollbar(outer,orient="vertical",command=canvas.yview,style="Vertical.TScrollbar"); scroll.pack(side="right",fill="y")
        canvas.configure(yscrollcommand=scroll.set); form=tk.Frame(canvas,bg=BG); win=canvas.create_window((0,0),window=form,anchor="nw")
        form.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all"))); canvas.bind("<Configure>",lambda e:canvas.itemconfigure(win,width=e.width))
        proxy_card,p=self._card(form,"Подключение HAPP","Локальный HTTP inbound для системных приложений",CYAN,"⇄"); proxy_card.pack(fill="x",pady=(0,10))
        self.proxy_entry=self._field(p,"Адрес прокси HAPP (host:port)",self.s.proxy_server); self.bypass_entry=self._field(p,"Адреса Windows в обход прокси",self.s.proxy_bypass)
        tk.Label(p,text=self._t("Нужен активный HTTP inbound на 127.0.0.1. Адрес можно взять из текущих настроек прокси Windows."),bg=CARD,fg=MUTED,font=("Segoe UI",8),wraplength=780,justify="left").pack(anchor="w",pady=(7,5))
        row=tk.Frame(p,bg=CARD); row.pack(anchor="w",pady=(4,10)); self._button(row,"Подставить текущий адрес",self.import_current_proxy,"secondary").pack(side="left",padx=(0,8)); self._button(row,"Восстановить исходные настройки",self.restore_proxy,"secondary").pack(side="left")
        voice_card,v=self._card(form,"Голосовое управление","Vosk распознаёт речь локально",PINK,"◉"); voice_card.pack(fill="x",pady=10)
        self.model_entry=self._field(v,"Папка распакованной модели Vosk",self.s.model_path); self._button(v,"Выбрать папку модели…",self.choose_model,"secondary").pack(anchor="w",pady=(6,5))
        self.on_entry=self._field(v,"Фраза включения прокси",self.s.keyword_on); self.off_entry=self._field(v,"Фраза прямого подключения",self.s.keyword_off); self.stat_entry=self._field(v,"Фраза статуса",self.s.keyword_status)
        self.mic_entry=self._field(v,"Индекс микрофона (пусто — устройство Windows по умолчанию)",self.s.microphone); self.sens_var=tk.DoubleVar(value=self.s.sensitivity)
        tk.Label(v,text=self._t("Порог приблизительного совпадения"),bg=CARD,fg=MUTED,font=("Segoe UI",8)).pack(anchor="w",pady=(8,3)); ttk.Scale(v,from_=0.55,to=1.0,variable=self.sens_var,orient="horizontal").pack(fill="x",pady=(0,8))
        self.lang_var=tk.StringVar(value=self.s.language); tk.Label(v,text=self._t("Язык модели"),bg=CARD,fg=MUTED,font=("Segoe UI",8)).pack(anchor="w",pady=(6,4)); ttk.Combobox(v,textvariable=self.lang_var,values=["ru","en"],state="readonly",width=12).pack(anchor="w",pady=(0,9))
        prefs_card,prefs=self._card(form,"Поведение приложения","Запуск и уведомления",GREEN,"⚙"); prefs_card.pack(fill="x",pady=10)
        self.auto_var=tk.BooleanVar(value=self.s.autostart); self.notify_var=tk.BooleanVar(value=self.s.notifications); self.bg_var=tk.BooleanVar(value=self.s.run_in_background)
        for text,var in [("Автозапуск вместе с Windows",self.auto_var),("Системные уведомления",self.notify_var),("Закрытие окна сворачивает в трей",self.bg_var)]: tk.Checkbutton(prefs,text=self._t(text),variable=var,bg=CARD,fg=TEXT,selectcolor=CARD_HI,activebackground=CARD,activeforeground=TEXT,font=("Segoe UI",9)).pack(anchor="w",pady=4)
        tk.Label(prefs,text=self._t("Язык интерфейса"),bg=CARD,fg=MUTED,font=("Segoe UI",8)).pack(anchor="w",pady=(10,4))
        self.ui_lang_var=tk.StringVar(value="English" if self.s.ui_language=="en" else "Русский")
        ttk.Combobox(prefs,textvariable=self.ui_lang_var,values=["Русский","English"],state="readonly",width=14).pack(anchor="w")
        self._button(prefs,"Сохранить настройки",self.save_settings,"primary").pack(anchor="w",pady=(11,15))

    def choose_model(self):
        p=filedialog.askdirectory(title=self._t("Выберите папку модели Vosk"),mustexist=True)
        if p: self.model_entry.delete(0,"end"); self.model_entry.insert(0,p)
    def save_settings(self):
        old=self.s.autostart; old_ui_language=self.s.ui_language
        self.s.proxy_server=self.proxy_entry.get().strip(); self.s.proxy_bypass=self.bypass_entry.get().strip(); self.s.model_path=self.model_entry.get().strip(); self.s.keyword_on=self.on_entry.get().strip().lower(); self.s.keyword_off=self.off_entry.get().strip().lower(); self.s.keyword_status=self.stat_entry.get().strip().lower(); self.s.language=self.lang_var.get(); self.s.ui_language="en" if self.ui_lang_var.get()=="English" else "ru"; self.s.microphone=self.mic_entry.get().strip(); self.s.sensitivity=self.sens_var.get(); self.s.autostart=self.auto_var.get(); self.s.notifications=self.notify_var.get(); self.s.run_in_background=self.bg_var.get()
        try:
            save_settings(self.s)
            if old != self.s.autostart: set_autostart(self.s.autostart)
            if old_ui_language!=self.s.ui_language: self._apply_ui_language()
            self.proxy=WindowsProxyController(self.s); self.refresh_status(); self.log("Настройки сохранены"); messagebox.showinfo(self._t("Сохранено"),self._t("Настройки обновлены."))
        except Exception as e: messagebox.showerror(self._t("Ошибка"),self._t(str(e)))

    def _apply_ui_language(self):
        page=self.page
        if self.tray:
            try: self.tray.stop()
            except Exception: logging.exception("Could not restart tray for language change")
            self.tray=None
        for child in self.root.winfo_children(): child.destroy()
        self.root.title(self._t("Voice VPN Assistant"))
        self._build_shell(); self.show_page(page); self._init_tray()

    def refresh_status(self):
        status=self.proxy.status(); active=status=="Через HAPP"; color=GREEN if active else (RED if status=="Напрямую" else ORANGE)
        if hasattr(self,"vpn_label") and self.vpn_label.winfo_exists(): self.vpn_label.config(text=self._t(status),fg=color)
        if hasattr(self,"client_label") and self.client_label.winfo_exists(): self.client_label.config(text=self._t(f"HTTP inbound: {self.s.proxy_server or 'не настроен'}"))
        if hasattr(self,"top_status"): self.top_status.config(text="●  "+self._t(status),fg=color)
    def _action(self,fn):
        ok,msg=fn(); self.log(msg); self.refresh_status()
        if not ok: messagebox.showwarning(self._t("Системный прокси"),self._t(msg))
        elif self.s.notifications: self.notify(self._t(msg))
    def connect(self): self._action(self.proxy.use_happ)
    def disconnect(self): self._action(self.proxy.use_direct)
    def restore_proxy(self): self._action(self.proxy.restore_previous)
    def import_current_proxy(self):
        address=self.proxy.current_proxy_address()
        if not address: messagebox.showwarning(self._t("Адрес не найден"),self._t("Подключите HAPP и включите системный HTTP inbound, затем попробуйте снова.")); return
        self.proxy_entry.delete(0,"end"); self.proxy_entry.insert(0,address); self.s.proxy_server=address; self.proxy=WindowsProxyController(self.s); save_settings(self.s)
        messagebox.showinfo(self._t("Адрес найден"),self._t(f"Используется локальный адрес {address}."))
    def _speak_status(self):
        state=self.proxy.status(); self.log("Статус: "+state); threading.Thread(target=speak_local,args=(self._t("Состояние прокси: ")+self._t(state),),daemon=True).start()
    def log(self,msg):
        stamp=datetime.now().strftime("%H:%M:%S"); self.history.insert(0,f"{stamp}   {msg}"); self.history=self.history[:40]; logging.info(msg)
        if hasattr(self,"history_box") and self.history_box.winfo_exists():
            self.history_box.delete(0,"end")
            for item in self.history[:10 if self.page=="overview" else 40]: self.history_box.insert("end",self._format_history(item))
    def _format_history(self,item):
        stamp,sep,message=item.partition("   ")
        return stamp+sep+self._t(message) if sep else self._t(item)
    def _voice_status(self,msg):
        def update():
            error="Голос недоступен:" in msg; fg=RED if error else (GREEN if "активен" in msg else MUTED)
            if hasattr(self,"mic_label") and self.mic_label.winfo_exists(): self.mic_label.config(text=self._t(msg),fg=fg)
            if hasattr(self,"voice_label") and self.voice_label.winfo_exists(): self.voice_label.config(text=self._t("Ошибка голосового модуля") if error else (self._t("Слушаю локально") if "активен" in msg else self._t(msg)),fg=RED if error else TEXT)
            if error: self.log(msg)
        try: self.root.after(0,update)
        except tk.TclError: pass
    def start_listening(self):
        self.s.listen=True; self.speech=SpeechListener(self.s,self.on_speech,self._voice_status); self.speech.start()
        if hasattr(self,"voice_label") and self.voice_label.winfo_exists(): self.voice_label.config(text=self._t("Загружаю локальную модель…"),fg=TEXT)
    def stop_listening(self):
        self.s.listen=False
        if self.speech: self.speech.stop()
        if hasattr(self,"voice_label") and self.voice_label.winfo_exists(): self.voice_label.config(text=self._t("Прослушивание выключено"),fg=TEXT)
        if hasattr(self,"mic_label") and self.mic_label.winfo_exists(): self.mic_label.config(text=self._t("Микрофон не активен"),fg=MUTED)
        save_settings(self.s)
    def toggle_listening(self):
        if self.s.listen: self.stop_listening()
        else: self.start_listening(); save_settings(self.s)
    def on_speech(self,text):
        t=text.lower(); self.root.after(0,lambda:self.log("Распознано: "+text))
        match=lambda phrase: bool(phrase and (phrase in t or SequenceMatcher(None,phrase,t).ratio()>=self.s.sensitivity))
        if match(self.s.keyword_off): self.root.after(0,self.disconnect)
        elif match(self.s.keyword_status): self.root.after(0,self._speak_status)
        elif match(self.s.keyword_on): self.root.after(0,self.connect)
        elif "vpn" in t and len(t.split())<=2: self.root.after(0,lambda:self.connect() if self.proxy.status()!="Через HAPP" else self.log("Прокси HAPP уже включён"))
    def _poll(self):
        if not self.closing: self.refresh_status(); self.root.after(2500,self._poll)
    def _init_tray(self):
        try:
            import pystray
            from PIL import Image
            image=Image.open(asset("app_icon.png")).convert("RGBA")
            menu=pystray.Menu(pystray.MenuItem(self._t("Открыть"),lambda:self.root.after(0,self.show),default=True),pystray.MenuItem(self._t("Через HAPP"),lambda:self.root.after(0,self.connect)),pystray.MenuItem(self._t("Напрямую"),lambda:self.root.after(0,self.disconnect)),pystray.MenuItem(self._t("Прослушивание"),lambda:self.root.after(0,self.toggle_listening)),pystray.MenuItem(self._t("Полный выход"),lambda:self.root.after(0,self.quit)))
            self.tray=pystray.Icon("VoiceVPN",image,"Voice VPN Assistant",menu); threading.Thread(target=self.tray.run,daemon=True).start()
        except Exception: logging.exception("Tray unavailable")
    def notify(self,text):
        try:
            from winotify import Notification
            Notification("Voice VPN Assistant",text=text,duration="short").show()
        except Exception: pass
    def hide(self): self.root.withdraw() if self.s.run_in_background else self.quit()
    def show(self): self.root.deiconify(); self.root.lift(); self.root.focus_force()
    def quit(self):
        self.closing=True
        if self.speech: self.speech.stop()
        if self.tray:
            try: self.tray.stop()
            except Exception: pass
        self.root.destroy()

def main():
    if os.name=="nt":
        ctypes.windll.kernel32.CreateMutexW(None,False,"Local\\VoiceVPNAssistant.Singleton")
        if ctypes.windll.kernel32.GetLastError()==183:
            ctypes.windll.user32.MessageBoxW(None,"Voice VPN Assistant уже запущен и находится в системном трее.","Voice VPN Assistant",0x40); return
    root=tk.Tk(); Assistant(root); root.mainloop()

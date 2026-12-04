"""
ATM Simulator page.
Fully gesture-controlled ATM — no real banking data.
Gestures in this mode control ONLY this simulator, not Windows.
"""

import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# ── ATM Colour palette ────────────────────────────────────────────────────────
A = {
    "bg":      "#141814",
    "screen":  "#101a15",
    "card":    "#202720",
    "accent":  "#c6ad79",
    "gold":    "#d5bd88",
    "green":   "#91ad8b",
    "red":     "#c98278",
    "text":    "#e8e9e2",
    "muted":   "#929a8f",
    "btn":     "#303830",
    "btn_hl":  "#485346",
    "border":  "#4d584c",
    "keypad":  "#202620",
}

# Fake bank data
FAKE_ACCOUNTS = {
    "1234": {"name": "Rahul Sharma",    "balance": 48250.75, "account": "XXXX-XXXX-4821"},
    "5678": {"name": "Priya Patel",     "balance": 125000.00,"account": "XXXX-XXXX-9034"},
    "0000": {"name": "Demo User",       "balance": 10000.00, "account": "XXXX-XXXX-0000"},
}

AMOUNTS = [500, 1000, 2000, 5000, 10000, 20000]


class ATMPage(tk.Frame):
    """Full ATM simulator with gesture navigation."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=A["bg"])
        self.app    = app
        self._state = "welcome"      # current ATM screen
        self._lang  = "en"
        self._pin_entered = ""
        self._account: Optional[dict] = None
        self._selected_amount = 0
        self._selected_index  = 0   # highlighted button index
        self._tx_history = []
        self._build()
        # Register ATM gesture callback
        app.dispatcher.set_atm_callback(self._on_gesture)

    # ------------------------------------------------------------------
    # UI scaffold
    # ------------------------------------------------------------------

    def _build(self):
        bf = tkfont.Font(family="Segoe UI", size=9)
        outer = tk.Frame(self, bg=A["bg"], padx=12, pady=10)
        outer.pack(fill="both", expand=True)
        machine = tk.Canvas(outer, bg=A["bg"], width=460, height=610,
                            highlightthickness=0)
        machine.pack(side="left", fill="y", padx=(0, 12))
        self._screen = tk.Frame(machine, bg=A["screen"])
        pad = tk.Frame(machine, bg=A["keypad"], padx=4, pady=2)
        self._build_keypad(pad)
        machine.bind("<Configure>", lambda e: self._draw_cabinet(e, pad))

        right = tk.Frame(outer, bg=A["bg"], padx=10)
        right.pack(side="left", fill="both", expand=True)
        tk.Label(right, text="Touchless ATM", font=tkfont.Font(
            family="Segoe UI", size=18, weight="bold"),
            bg=A["bg"], fg=A["text"]).pack(anchor="w")
        tk.Label(right, text="SIMULATION ONLY  ·  No real banking data",
                 font=tkfont.Font(family="Segoe UI", size=8),
                 bg=A["bg"], fg=A["muted"]).pack(anchor="w", pady=(3, 16))

        guide = tk.Frame(right, bg=A["card"], padx=14, pady=12)
        guide.pack(fill="x")
        tk.Label(guide, text="GESTURE CONTROLS", font=tkfont.Font(
            family="Segoe UI", size=9, weight="bold"),
            bg=A["card"], fg=A["gold"]).pack(anchor="w", pady=(0, 7))
        gestures = [
            ("Fist, thumb tucked", "Hold ½ second to select"),
            ("Thumb up", "Next number or choice"),
            ("Thumb down", "Previous number or choice"),
            ("V-sign swipe", "Next / previous choice"),
            ("Hold open palm", "Back or cancel"),
        ]
        for gesture, action in gestures:
            row = tk.Frame(guide, bg=A["card"])
            row.pack(fill="x", pady=4)
            tk.Label(row, text=gesture, font=bf, bg=A["card"],
                     fg=A["text"], anchor="w").pack(side="left")
            tk.Label(row, text=action, font=tkfont.Font(family="Segoe UI", size=8),
                     bg=A["card"], fg=A["muted"], anchor="e").pack(side="right")

        status = tk.Frame(right, bg=A["card"], padx=14, pady=12)
        status.pack(fill="x", pady=(12, 0))
        tk.Label(status, text="LAST GESTURE", font=tkfont.Font(
            family="Segoe UI", size=8, weight="bold"),
            bg=A["card"], fg=A["muted"]).pack(anchor="w")
        self._lbl_gesture = tk.Label(status, text="Waiting for gesture…",
                                     font=tkfont.Font(family="Segoe UI", size=13,
                                                      weight="bold"),
                                     bg=A["card"], fg=A["text"])
        self._lbl_gesture.pack(anchor="w", pady=(3, 8))
        self._lbl_action = tk.Label(status, text="ATM simulator ready",
                                    font=bf, bg=A["card"], fg=A["green"])
        self._lbl_action.pack(anchor="w")
        self._tracking = tk.Label(right,
                 text="Waiting for camera",
                 font=tkfont.Font(family="Segoe UI", size=8),
                 bg=A["bg"], fg=A["muted"], wraplength=330,
                 justify="left")
        self._tracking.pack(anchor="w", pady=(14, 0))
        self._resume = tk.Button(right, text="Resume gestures",
                                 command=lambda: self.app.engine.resume())
        self._show_welcome()

    def _draw_cabinet(self, event, pad):
        c = event.widget
        c.delete("cabinet")
        # The bottom deck fits all four keypad rows, even on a short window.
        top = min(36, max(6, event.height - 610))
        bottom = min(event.height - 19, top + 596)
        deck = bottom - pad.winfo_reqheight() - 63
        def rect(x1, y1, x2, y2, color, edge):
            c.create_rectangle(x1, y1, x2, y2, fill=color, outline=edge, tags="cabinet")
        def label(x, y, title, size):
            c.create_text(x, y, text=title, font=("Segoe UI", size, "bold"),
                          fill=A["gold"], tags="cabinet")
        c.create_oval(9, bottom-7, 449, bottom+15, fill="#070a08", outline="", tags="cabinet")
        c.create_polygon(347,top, 421,top+42, 421,bottom-47, 347,bottom,
                         fill="#202521", outline="#101510", tags="cabinet")
        c.create_polygon(347,top, 421,top+42, 347,top+42,
                         fill="#50584d", outline="#737b6e", tags="cabinet")
        rect(30,top,347,bottom,"#343b33","#818779")
        rect(41,top+46,337,bottom-24,"#242b24","#111711")
        rect(62,top+12,325,top+52,"#1b211b","#111611")
        label(193,top+24,"GESTUREBANK",11)
        label(193,top+40,"TOUCHLESS SELF SERVICE",6)
        rect(50,top+60,358,deck,"#72796c","#949b8c")
        rect(58,top+69,350,deck-8,"#080e0b","#252b25")
        for i in range(5):
            y = top+88 + i*(deck-top-110)/4
            for x in (40,367):
                c.create_oval(x-4,y-4,x+4,y+4,fill="#798174",outline="",tags="cabinet")
        c.create_window(64,top+76,anchor="nw",window=self._screen,width=280,
                        height=max(1,deck-top-90),tags="cabinet")
        label(86,deck+56,"CARD",7)
        c.create_rectangle(61,deck+30,115,deck+42, fill="#090e0b", outline="#767d70",
                           tags=("cabinet", "reader"))
        c.tag_bind("reader","<Button-1>",self._insert_demo_card)
        c.create_window(205,deck+6,anchor="n",window=pad,tags="cabinet")
        rect(82,bottom-53,315,bottom-28,"#171c17","#737b6d")
        rect(103,bottom-47,294,bottom-41,"#050805","#565f52")
        label(198,bottom-34,"CASH DISPENSER",6)
        label(189,bottom-10,"DEMO UNIT  ·  SIMULATED TRANSACTIONS",6)

    def _insert_demo_card(self, event):
        if self._state == "welcome":
            self._show_pin_entry()

    def _build_keypad(self, parent):
        keys = [
            ["1","2","3"],
            ["4","5","6"],
            ["7","8","9"],
            ["*","0","#"],
        ]
        self._keys = {}
        for row in keys:
            r = tk.Frame(parent, bg=A["keypad"])
            r.pack()
            for k in row:
                button = tk.Button(r, text={"*": "CLR", "#": "OK"}.get(k, k),
                          font=tkfont.Font(family="Consolas", size=11, weight="bold"),
                          bg=A["btn"], fg=A["text"],
                          width=4, pady=1, relief="flat",
                          cursor="hand2",
                          command=lambda x=k: self._keypad_press(x)
                          )
                button.pack(side="left", padx=2, pady=1)
                self._keys[k] = button

    # ------------------------------------------------------------------
    # Screen renderer helpers
    # ------------------------------------------------------------------

    def _clear_screen(self):
        self._key_index = 0
        self._highlight_key()
        for w in self._screen.winfo_children():
            w.destroy()

    def _screen_label(self, text, font_size=11, color=None, **kwargs):
        tk.Label(
            self._screen, text=text,
            font=tkfont.Font(family="Segoe UI", size=font_size, weight="bold"),
            bg=A["screen"], fg=color or A["text"],
            **kwargs
        ).pack(**{k: v for k, v in kwargs.items()
                  if k in ("anchor", "pady", "padx", "fill")})

    def _screen_btn(self, parent, text, color=None, command=None, selected=False):
        bg = (color or A["btn_hl"]) if selected else A["btn"]
        b  = tk.Button(
            parent, text=text,
            font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
            bg=bg, fg=A["text"] if not selected else A["bg"],
            relief="flat", padx=12, pady=6, cursor="hand2",
            command=command or (lambda: None),
        )
        b.pack(side="left", padx=5, pady=4)
        return b

    # ------------------------------------------------------------------
    # ATM screens
    # ------------------------------------------------------------------

    def _show_welcome(self):
        self._state = "welcome"
        self._clear_screen()
        s = self._screen
        tk.Label(s, text="", bg=A["screen"]).pack(pady=4)
        tk.Label(s, text="Welcome to",
                 font=tkfont.Font(family="Segoe UI", size=10),
                 bg=A["screen"], fg=A["muted"]).pack()
        tk.Label(s, text="GestureBank",
                 font=tkfont.Font(family="Segoe UI", size=22, weight="bold"),
                 bg=A["screen"], fg=A["gold"]).pack()
        tk.Label(s, text="Touchless Banking Experience",
                 font=tkfont.Font(family="Segoe UI", size=9),
                 bg=A["screen"], fg=A["muted"]).pack(pady=(2, 8))

        lang_row = tk.Frame(s, bg=A["screen"])
        lang_row.pack()
        for code, label in [("en","  English  "), ("hi","  हिन्दी  ")]:
            sel = self._lang == code
            tk.Button(
                lang_row, text=label,
                font=tkfont.Font(family="Segoe UI", size=10, weight="bold"),
                bg=A["accent"] if sel else A["btn"],
                fg=A["bg"] if sel else A["text"],
                relief="flat", padx=10, pady=5, cursor="hand2",
                command=lambda c=code: self._select_lang(c),
            ).pack(side="left", padx=8)

        tk.Label(s, text="Insert card or use gesture to begin",
                 font=tkfont.Font(family="Segoe UI", size=8),
                 bg=A["screen"], fg=A["muted"]).pack()

        tk.Button(s, text="  Tap / Gesture to Start  ",
                  font=tkfont.Font(family="Segoe UI", size=11, weight="bold"),
                  bg=A["accent"], fg=A["bg"],
                  relief="flat", padx=20, pady=6, cursor="hand2",
                  command=self._show_pin_entry).pack(pady=7)

    def _select_lang(self, code):
        self._lang = code
        self._show_welcome()

    def _show_pin_entry(self):
        self._state = "pin"
        self._pin_entered = ""
        self._clear_screen()
        s = self._screen
        tk.Label(s, text="Enter PIN",
                 font=tkfont.Font(family="Segoe UI", size=14, weight="bold"),
                 bg=A["screen"], fg=A["accent"]).pack(pady=(20, 8))
        tk.Label(s, text="Thumb up: next. Thumb down: previous. Fist: press.",
                 font=tkfont.Font(family="Segoe UI", size=8),
                 bg=A["screen"], fg=A["muted"]).pack()

        self._pin_display = tk.Label(
            s, text="○ ○ ○ ○",
            font=tkfont.Font(family="Segoe UI", size=18),
            bg=A["screen"], fg=A["gold"]
        )
        self._pin_display.pack(pady=12)

        self._pin_feedback = tk.Label(s, text="",
                                      font=tkfont.Font(family="Segoe UI", size=9),
                                      bg=A["screen"], fg=A["red"])
        self._pin_feedback.pack()

        row = tk.Frame(s, bg=A["screen"])
        row.pack(pady=8)
        tk.Button(row, text="✓  Confirm",
                  font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                  bg=A["green"], fg=A["bg"], relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._verify_pin).pack(side="left", padx=8)
        tk.Button(row, text="✗  Clear",
                  font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                  bg=A["red"], fg="white", relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._clear_pin).pack(side="left")

        tk.Label(s, text="\nHint: try PIN 1234, 5678, or 0000",
                 font=tkfont.Font(family="Segoe UI", size=7),
                 bg=A["screen"], fg=A["muted"]).pack()

    def _highlight_key(self):
        for index, (key, button) in enumerate(self._keys.items()):
            selected = self._state in ("pin", "deposit") and index == self._key_index
            button.configure(bg=A["accent"] if selected else A["btn"],
                             fg=A["bg"] if selected else A["text"])

    def _keypad_press(self, key):
        if self._state == "deposit":
            if key == "#":
                self._do_deposit()
            elif key == "*":
                self._dep_var.set("")
            else:
                self._dep_var.set(self._dep_var.get() + key)
        elif self._state == "pin":
            if key == "*":
                self._clear_pin()
            elif key == "#":
                self._verify_pin()
            elif len(self._pin_entered) < 4:
                self._pin_entered += key
                dots = "● " * len(self._pin_entered) + "○ " * (4 - len(self._pin_entered))
                self._pin_display.configure(text=dots.strip())

    def _clear_pin(self):
        self._pin_entered = ""
        self._pin_display.configure(text="○ ○ ○ ○")

    def _verify_pin(self):
        if self._pin_entered in FAKE_ACCOUNTS:
            self._account = FAKE_ACCOUNTS[self._pin_entered]
            self._show_menu()
        else:
            self._pin_feedback.configure(text="✗  Invalid PIN. Try again.")
            self._clear_pin()

    def _show_menu(self):
        self._state = "menu"
        self._selected_index = 0
        self._clear_screen()
        s = self._screen
        name = self._account["name"]
        tk.Label(s, text=f"Welcome, {name.split()[0]}!",
                 font=tkfont.Font(family="Segoe UI", size=12, weight="bold"),
                 bg=A["screen"], fg=A["gold"]).pack(pady=(14, 4))
        tk.Label(s, text="Select a service:",
                 font=tkfont.Font(family="Segoe UI", size=9),
                 bg=A["screen"], fg=A["muted"]).pack()

        self._menu_btns = []
        services = [
            ("💰  Balance Enquiry",   self._show_balance),
            ("💵  Cash Withdrawal",   self._show_withdrawal),
            ("📤  Deposit",           self._show_deposit),
            ("📋  Mini Statement",    self._show_statement),
            ("🚪  Exit",              self._show_welcome),
        ]
        btn_frame = tk.Frame(s, bg=A["screen"])
        btn_frame.pack(pady=10)
        for i, (label, cmd) in enumerate(services):
            sel = i == self._selected_index
            b = tk.Button(
                btn_frame, text=label,
                font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                bg=A["accent"] if sel else A["btn"],
                fg=A["bg"] if sel else A["text"],
                relief="flat", width=22, pady=3, cursor="hand2",
                command=cmd,
            )
            b.pack(pady=1)
            self._menu_btns.append((b, cmd))

        tk.Label(s, text="Thumb to move   /   Fist to select",
                 font=tkfont.Font(family="Segoe UI", size=7),
                 bg=A["screen"], fg=A["muted"]).pack(pady=(8, 0))

    def _show_balance(self):
        self._state = "balance"
        self._clear_screen()
        s = self._screen
        bal = self._account["balance"]
        acc = self._account["account"]
        tk.Label(s, text="Balance Enquiry",
                 font=tkfont.Font(family="Segoe UI", size=13, weight="bold"),
                 bg=A["screen"], fg=A["accent"]).pack(pady=(20, 8))
        tk.Label(s, text=f"Account: {acc}",
                 font=tkfont.Font(family="Consolas", size=9),
                 bg=A["screen"], fg=A["muted"]).pack()
        tk.Label(s, text=f"₹ {bal:,.2f}",
                 font=tkfont.Font(family="Segoe UI", size=26, weight="bold"),
                 bg=A["screen"], fg=A["green"]).pack(pady=14)
        tk.Label(s, text="Available Balance",
                 font=tkfont.Font(family="Segoe UI", size=8),
                 bg=A["screen"], fg=A["muted"]).pack()
        row = tk.Frame(s, bg=A["screen"])
        row.pack(pady=12)
        tk.Button(row, text="⬅  Back", font=tkfont.Font(family="Segoe UI", size=9),
                  bg=A["btn"], fg=A["text"], relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._show_menu).pack(side="left", padx=6)
        tk.Button(row, text="🏠  Main Menu", font=tkfont.Font(family="Segoe UI", size=9),
                  bg=A["btn_hl"], fg=A["text"], relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._show_menu).pack(side="left")

    def _show_withdrawal(self):
        self._state = "withdraw"
        self._selected_amount = AMOUNTS[0]
        self._selected_index = 0
        self._clear_screen()
        s = self._screen
        tk.Label(s, text="Cash Withdrawal",
                 font=tkfont.Font(family="Segoe UI", size=13, weight="bold"),
                 bg=A["screen"], fg=A["accent"]).pack(pady=(12, 4))
        tk.Label(s, text="Thumb up/down to choose. Close fist to withdraw.",
                 font=tkfont.Font(family="Segoe UI", size=8),
                 bg=A["screen"], fg=A["muted"]).pack()

        self._amt_btns = []
        grid = tk.Frame(s, bg=A["screen"])
        grid.pack(pady=6)
        for i, amt in enumerate(AMOUNTS):
            sel = amt == self._selected_amount
            b = tk.Button(
                grid, text=f"₹{amt:,}",
                font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                bg=A["accent"] if sel else A["btn"],
                fg=A["bg"] if sel else A["text"],
                relief="flat", width=8, pady=5, cursor="hand2",
                command=lambda a=amt: self._select_amount(a),
            )
            b.grid(row=i//3, column=i%3, padx=4, pady=3)
            self._amt_btns.append((b, amt))

        row = tk.Frame(s, bg=A["screen"])
        row.pack(pady=6)
        tk.Button(row, text="✓  Withdraw",
                  font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                  bg=A["green"], fg=A["bg"], relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._do_withdraw).pack(side="left", padx=6)
        tk.Button(row, text="✗  Cancel",
                  font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                  bg=A["red"], fg="white", relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._show_menu).pack(side="left")

    def _select_amount(self, amt):
        self._selected_amount = amt
        if hasattr(self, "_amt_btns"):
            self._selected_index = AMOUNTS.index(amt)
            for button, amount in self._amt_btns:
                selected = amount == amt
                button.configure(
                    bg=A["accent"] if selected else A["btn"],
                    fg=A["bg"] if selected else A["text"],
                )

    def _do_withdraw(self):
        if self._selected_amount > self._account["balance"]:
            self._show_error("Insufficient balance!")
            return
        self._account["balance"] -= self._selected_amount
        self._tx_history.append(
            f"Withdrawal ₹{self._selected_amount:,}  —  {time.strftime('%H:%M:%S')}"
        )
        self._show_success(
            f"₹{self._selected_amount:,} dispensed!\n"
            f"Remaining: ₹{self._account['balance']:,.2f}"
        )

    def _show_deposit(self):
        self._state = "deposit"
        self._clear_screen()
        s = self._screen
        tk.Label(s, text="Deposit",
                 font=tkfont.Font(family="Segoe UI", size=13, weight="bold"),
                 bg=A["screen"], fg=A["accent"]).pack(pady=(20, 8))
        tk.Label(s, text="Simulated deposit — enter amount:",
                 font=tkfont.Font(family="Segoe UI", size=8),
                 bg=A["screen"], fg=A["muted"]).pack()

        self._dep_var = tk.StringVar(value="")
        tk.Entry(s, textvariable=self._dep_var,
                 font=tkfont.Font(family="Consolas", size=14),
                 bg=A["card"], fg=A["gold"], insertbackground=A["accent"],
                 relief="flat", width=12, justify="center").pack(pady=10)

        row = tk.Frame(s, bg=A["screen"])
        row.pack(pady=4)
        tk.Button(row, text="✓  Deposit",
                  font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                  bg=A["green"], fg=A["bg"], relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._do_deposit).pack(side="left", padx=6)
        tk.Button(row, text="✗  Cancel",
                  font=tkfont.Font(family="Segoe UI", size=9, weight="bold"),
                  bg=A["red"], fg="white", relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._show_menu).pack(side="left")

    def _do_deposit(self):
        try:
            amt = float(self._dep_var.get())
            if amt <= 0:
                raise ValueError
        except ValueError:
            self._show_error("Invalid amount.")
            return
        self._account["balance"] += amt
        self._tx_history.append(
            f"Deposit ₹{amt:,.0f}  —  {time.strftime('%H:%M:%S')}"
        )
        self._show_success(f"₹{amt:,.0f} deposited!\nBalance: ₹{self._account['balance']:,.2f}")

    def _show_statement(self):
        self._state = "statement"
        self._clear_screen()
        s = self._screen
        tk.Label(s, text="Mini Statement",
                 font=tkfont.Font(family="Segoe UI", size=13, weight="bold"),
                 bg=A["screen"], fg=A["accent"]).pack(pady=(10, 4))
        tk.Label(s, text=f"Account: {self._account['account']}",
                 font=tkfont.Font(family="Consolas", size=8),
                 bg=A["screen"], fg=A["muted"]).pack()

        txs = self._tx_history[-5:] if self._tx_history else ["No transactions yet"]
        for tx in reversed(txs):
            tk.Label(s, text=f"  {tx}",
                     font=tkfont.Font(family="Consolas", size=8),
                     bg=A["screen"], fg=A["text"], anchor="w").pack(fill="x", padx=20)

        tk.Button(s, text="⬅  Back to Menu",
                  font=tkfont.Font(family="Segoe UI", size=9),
                  bg=A["btn"], fg=A["text"], relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._show_menu).pack(pady=10)

    def _show_success(self, msg):
        self._state = "success"
        self._clear_screen()
        s = self._screen
        tk.Label(s, text="✓",
                 font=tkfont.Font(family="Segoe UI", size=36),
                 bg=A["screen"], fg=A["green"]).pack(pady=(20, 4))
        tk.Label(s, text="Transaction Successful",
                 font=tkfont.Font(family="Segoe UI", size=12, weight="bold"),
                 bg=A["screen"], fg=A["green"]).pack()
        tk.Label(s, text=msg,
                 font=tkfont.Font(family="Segoe UI", size=9),
                 bg=A["screen"], fg=A["text"], justify="center").pack(pady=8)
        row = tk.Frame(s, bg=A["screen"])
        row.pack(pady=8)
        tk.Button(row, text="⬅  Another Transaction",
                  font=tkfont.Font(family="Segoe UI", size=9),
                  bg=A["btn_hl"], fg=A["text"], relief="flat", padx=10, pady=5,
                  cursor="hand2", command=self._show_menu).pack(side="left", padx=4)
        tk.Button(row, text="🚪  Exit",
                  font=tkfont.Font(family="Segoe UI", size=9),
                  bg=A["btn"], fg=A["text"], relief="flat", padx=10, pady=5,
                  cursor="hand2", command=self._show_welcome).pack(side="left")

    def _show_error(self, msg):
        self._state = "error"
        self._clear_screen()
        s = self._screen
        tk.Label(s, text="✗",
                 font=tkfont.Font(family="Segoe UI", size=36),
                 bg=A["screen"], fg=A["red"]).pack(pady=(20, 4))
        tk.Label(s, text="Transaction Failed",
                 font=tkfont.Font(family="Segoe UI", size=12, weight="bold"),
                 bg=A["screen"], fg=A["red"]).pack()
        tk.Label(s, text=msg,
                 font=tkfont.Font(family="Segoe UI", size=9),
                 bg=A["screen"], fg=A["text"]).pack(pady=8)
        tk.Button(s, text="⬅  Try Again",
                  font=tkfont.Font(family="Segoe UI", size=9),
                  bg=A["btn"], fg=A["text"], relief="flat", padx=12, pady=5,
                  cursor="hand2", command=self._show_menu).pack(pady=6)

    # ------------------------------------------------------------------
    # Gesture handler
    # ------------------------------------------------------------------

    def _on_gesture(self, hand_id: str, gesture: str, action: str) -> None:
        """Called by ModeDispatcher when ATM mode is active."""
        if action == "select":
            label, command = "Select", self._atm_select
        elif action == "previous" or gesture == "two_finger_slap_left":
            label, command = "Previous choice", lambda: self._atm_navigate(-1)
        elif action == "next" or gesture == "two_finger_slap_right":
            label, command = "Next choice", lambda: self._atm_navigate(1)
        elif gesture == "open_palm":
            label, command = "Back", self._atm_back
        else:
            return
        self._lbl_gesture.configure(text="Closed fist" if gesture == "grab" else gesture.replace("_", " ").title())
        self._lbl_action.configure(text=label)
        command()

    def _atm_select(self):
        """Confirm / press currently highlighted button."""
        if self._state == "welcome":
            self._show_pin_entry()
        elif self._state in ("pin", "deposit"):
            key = tuple(self._keys)[self._key_index]
            self._keypad_press(key)
        elif self._state == "menu" and self._menu_btns:
            _, cmd = self._menu_btns[self._selected_index]
            cmd()
        elif self._state == "withdraw":
            self._do_withdraw()
        elif self._state in ("balance", "statement", "success", "error"):
            self._show_menu()

    def _atm_navigate(self, direction: int):
        """Move highlight up/down."""
        if self._state in ("pin", "deposit"):
            self._key_index = (self._key_index + direction) % len(self._keys)
            self._highlight_key()
        elif self._state == "menu" and hasattr(self, "_menu_btns"):
            n = len(self._menu_btns)
            self._selected_index = (self._selected_index + direction) % n
            for i, (b, _) in enumerate(self._menu_btns):
                sel = i == self._selected_index
                b.configure(
                    bg=A["accent"] if sel else A["btn"],
                    fg=A["bg"]     if sel else A["text"],
                )
        elif self._state == "withdraw" and hasattr(self, "_amt_btns"):
            n = len(self._amt_btns)
            self._selected_index = (self._selected_index + direction) % n
            for i, (b, amt) in enumerate(self._amt_btns):
                sel = i == self._selected_index
                b.configure(
                    bg=A["accent"] if sel else A["btn"],
                    fg=A["bg"]     if sel else A["text"],
                )
                if sel:
                    self._selected_amount = amt

    def _atm_back(self):
        nav = {
            "balance":   self._show_menu,
            "withdraw":  self._show_menu,
            "deposit":   self._show_menu,
            "statement": self._show_menu,
            "menu":      self._show_welcome,
            "success":   self._show_menu,
            "error":     self._show_menu,
            "pin":       self._show_welcome,
        }
        fn = nav.get(self._state)
        if fn:
            fn()

    def on_show(self):
        self.app.dispatcher.set_mode("atm")
        self.app.dispatcher.set_atm_callback(self._on_gesture)

    def on_engine_tick(self):
        state = self.app.engine.state
        with state.lock:
            paused, camera, tracked = state.paused, state.camera_ok, bool(state.landmarks)
        if paused:
            self._tracking.configure(text="Gesture control paused")
            self._resume.pack(anchor="w")
        else:
            self._resume.pack_forget()
            message = "Waiting for camera"
            if camera:
                message = ("Hand detected. Relax your hand between gestures."
                           if tracked else "Show one hand to the camera.")
            self._tracking.configure(text=message)

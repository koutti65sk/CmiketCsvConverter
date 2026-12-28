import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from converter import excel_to_csv
from excel_reader import list_convertible_sheets


BG = "#edf2f8"
INK = "#18273c"
MUTED = "#50627a"
BLUE = "#235bd0"


class ConverterWindow:
    def __init__(self, root):
        self.root = root
        self.root.title("Comiket CSV Converter")
        self.root.geometry("820x690")
        self.root.minsize(680, 650)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        self.source = None
        self.sheet_names = []
        self.output = None
        self.completed_output = None
        self.mode = tk.StringVar(value="3")
        self.limit = tk.StringVar(value="150")
        self.as_zip = tk.BooleanVar(value=True)
        self.name = tk.StringVar()
        self.status = tk.StringVar(value="Excelファイルを選択してください。")
        self.details_shown = False
        self.configure_styles()
        self.build()
        self.root.after(50, self.poll)

    def configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", font=("Yu Gothic UI", 10), foreground=INK)
        style.configure("Card.TFrame", background="white")
        style.configure("Card.TLabel", background="white")
        style.configure("Hint.TLabel", background="white", foreground=MUTED)
        style.configure("Section.TLabel", background="white", font=("Yu Gothic UI", 12, "bold"))
        style.configure("Card.TRadiobutton", background="white")
        style.configure("Card.TCheckbutton", background="white")
        style.configure("TButton", padding=(12, 6))
        style.configure("Primary.TButton", background=BLUE, foreground="white",
                        font=("Yu Gothic UI", 11, "bold"), padding=(18, 8))
        style.map("Primary.TButton", background=[("disabled", "#7387a8"), ("active", "#1949b1")],
                  foreground=[("disabled", "white")])
        style.configure("Horizontal.TProgressbar", background=BLUE, troughcolor="#dce5f3")

    def card(self, title):
        frame = ttk.Frame(self.body, style="Card.TFrame", padding=(16, 11))
        frame.pack(fill="x", pady=(0, 8))
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text=title, style="Section.TLabel").grid(row=0, column=0, sticky="w")
        return frame

    def build(self):
        header = tk.Frame(self.root, bg=INK, padx=24, pady=13)
        header.pack(fill="x")
        tk.Label(header, text="コミケ買い物リスト変換", bg=INK, fg="white",
                 font=("Yu Gothic UI", 21, "bold")).pack(anchor="w")
        tk.Label(header, text="Excel の買い物リストを Caico 用 ZIP に変換",
                 bg=INK, fg="#c9dcfb", font=("Yu Gothic UI", 10)).pack(anchor="w")
        self.body = tk.Frame(self.root, bg=BG, padx=20, pady=12)
        self.body.pack(fill="both", expand=True)

        source = self.card("1  Excelを選ぶ")
        self.source_label = ttk.Label(source, text="選択されていません（.xlsx）",
                                      style="Hint.TLabel")
        self.source_label.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.source_button = ttk.Button(source, text="Excelを選択…", command=self.choose_source)
        self.source_button.grid(row=0, column=1, rowspan=2, padx=(10, 0))
        source.bind("<Configure>", lambda event: self.source_label.configure(wraplength=max(200, event.width - 170)))
        sheet_row = ttk.Frame(source, style="Card.TFrame")
        sheet_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Label(sheet_row, text="変換するシート", style="Card.TLabel").pack(side="left")
        self.sheet_choice = ttk.Combobox(sheet_row, width=28)
        self.sheet_choice.pack(side="left", padx=(10, 0))

        options = self.card("2  読み込み範囲")
        modes = ttk.Frame(options, style="Card.TFrame")
        modes.grid(row=1, column=0, sticky="w", pady=(5, 2))
        self.mode_buttons = []
        for label, value in [("地区が空白まで", "3"), ("指定行まで", "2")]:
            button = ttk.Radiobutton(modes, text=label, value=value, variable=self.mode,
                                     command=self.update_controls, style="Card.TRadiobutton")
            button.pack(side="left", padx=(0, 16))
            self.mode_buttons.append(button)
        self.limit_entry = ttk.Entry(modes, textvariable=self.limit, width=7)
        self.limit_entry.pack(side="left")
        ttk.Label(modes, text=" 行（見出しを除く）", style="Card.TLabel").pack(side="left")
        self.range_hint = ttk.Label(options, style="Hint.TLabel", wraplength=575)
        self.range_hint.grid(row=2, column=0, sticky="w")

        save = self.card("3  保存先と形式")
        self.destination_label = ttk.Label(save, text="Excelと同じフォルダ", style="Hint.TLabel")
        self.destination_label.grid(row=1, column=0, sticky="ew", pady=(4, 3))
        self.destination_label.bind("<Configure>", lambda event: self.destination_label.configure(wraplength=event.width))
        self.folder_button = ttk.Button(save, text="保存先を選択…", command=self.choose_output)
        self.folder_button.grid(row=1, column=1, padx=(8, 0))
        self.reset_button = ttk.Button(save, text="既定に戻す", command=self.reset_output)
        self.reset_button.grid(row=1, column=2, padx=(8, 0))
        fields = ttk.Frame(save, style="Card.TFrame")
        fields.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        ttk.Label(fields, text="保存名（任意）", style="Card.TLabel").pack(side="left")
        self.name_entry = ttk.Entry(fields, textvariable=self.name, width=22)
        self.name_entry.pack(side="left", padx=(8, 16))
        self.zip_button = ttk.Checkbutton(fields, text="Caico用 ZIPを作成", variable=self.as_zip,
                                          command=self.update_controls, style="Card.TCheckbutton")
        self.zip_button.pack(side="left")

        actions = tk.Frame(self.body, bg=BG)
        actions.pack(fill="x", pady=(2, 5))
        self.convert_button = ttk.Button(actions, style="Primary.TButton", command=self.start)
        self.convert_button.pack(side="left")
        self.cancel_button = ttk.Button(actions, text="キャンセル", command=self.request_cancel)
        self.cancel_button.pack(side="left", padx=8)
        self.open_button = ttk.Button(actions, text="出力フォルダを開く", command=self.open_output)
        self.open_button.pack(side="right")
        self.progress = ttk.Progressbar(self.body, maximum=100)
        self.progress.pack(fill="x", pady=(2, 3))
        status_row = tk.Frame(self.body, bg=BG)
        status_row.pack(fill="x")
        tk.Label(status_row, textvariable=self.status, bg=BG, fg=INK,
                 font=("Yu Gothic UI", 10)).pack(side="left")
        self.details_button = ttk.Button(status_row, text="ログを表示", command=self.toggle_details)
        self.details_button.pack(side="right")
        self.details = ttk.Frame(self.body)
        self.log = tk.Text(self.details, height=5, wrap="word", state="disabled",
                           font=("Yu Gothic UI", 9), relief="flat", padx=8, pady=5)
        scroll = ttk.Scrollbar(self.details, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.update_controls()

    def update_controls(self):
        enabled = "disabled" if self.busy else "normal"
        for widget in [self.source_button, self.folder_button, self.reset_button,
                       self.name_entry, self.zip_button, *self.mode_buttons]:
            widget.configure(state=enabled)
        self.limit_entry.configure(state=enabled if self.mode.get() == "2" else "disabled")
        self.sheet_choice.configure(state="readonly" if not self.busy and self.sheet_names else "disabled")
        self.range_hint.configure(text={
            "3": "「地区」が最初に空欄になった行の手前まで読み込みます。",
            "2": "C109の全商品を取り込む場合は53行以上を指定します。",
        }[self.mode.get()])
        self.convert_button.configure(
            text="Caico用 ZIPに変換" if self.as_zip.get() else "CSVに変換",
            state=enabled if self.sheet_names else "disabled",
        )
        self.cancel_button.configure(state="normal" if self.busy else "disabled")
        self.open_button.configure(state="normal" if self.completed_output and not self.busy else "disabled")

    def choose_source(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            sheet_names = list_convertible_sheets(path)
        except Exception as exc:
            messagebox.showerror("Excelの読み込み", str(exc), parent=self.root)
            return
        self.source = Path(path)
        self.sheet_names = sheet_names
        self.source_label.configure(text=self.source.name)
        all_label = "すべての対象シート"
        while all_label in sheet_names:
            all_label += "（一括）"
        self.sheet_choice.configure(values=[all_label, *sheet_names] if sheet_names else [])
        if sheet_names:
            self.sheet_choice.current(0)
            self.status.set("変換するシートを選べます。")
        else:
            self.sheet_choice.set("")
            self.status.set("「購入内容」列があるシートが見つかりません。")
        self.update_controls()

    def choose_output(self):
        path = filedialog.askdirectory(parent=self.root)
        if path:
            self.output = Path(path)
            self.destination_label.configure(text=str(self.output))

    def reset_output(self):
        self.output = None
        self.destination_label.configure(text="Excelと同じフォルダ")

    def toggle_details(self):
        self.details_shown = not self.details_shown
        if self.details_shown:
            self.details.pack(fill="both", expand=True, pady=(4, 0))
        else:
            self.details.pack_forget()
        self.details_button.configure(text="ログを閉じる" if self.details_shown else "ログを表示")

    def write_log(self, line, clear=False):
        self.log.configure(state="normal")
        if clear:
            self.log.delete("1.0", "end")
        else:
            self.log.insert("end", line + "\n")
            self.log.see("end")
        self.log.configure(state="disabled")

    def start(self):
        if not self.sheet_names or self.busy:
            return
        selected = self.sheet_choice.current()
        if selected < 0:
            return
        sheet_names = self.sheet_names if selected == 0 else [self.sheet_names[selected - 1]]
        mode = self.mode.get()
        try:
            limit = int(self.limit.get()) if mode == "2" else None
            if limit is not None and limit < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("読み込み行数", "1以上の整数を入力してください。", parent=self.root)
            return
        name = self.name.get().strip()
        if any(ch in name for ch in '<>:"/\\|?*') or name in {".", ".."}:
            messagebox.showerror("保存名", "保存名に使えない文字が含まれています。", parent=self.root)
            return
        output = self.output or self.source.parent
        self.cancel.clear()
        self.busy = True
        self.completed_output = None
        self.progress["value"] = 0
        self.write_log("", clear=True)
        self.status.set("Excelを読み込んでいます…")
        self.update_controls()
        threading.Thread(target=self.run_conversion,
                         args=(self.source, mode, limit, output, name, self.as_zip.get(), sheet_names),
                         daemon=True).start()

    def run_conversion(self, source, mode, limit, output, name, as_zip, sheet_names):
        def overwrite(csv_path, zip_path):
            response = queue.Queue(maxsize=1)
            self.events.put(("overwrite", (zip_path if as_zip else csv_path, response)))
            return response.get()

        try:
            result = excel_to_csv(
                source, mode=mode, max_rows=limit, output_dir=output, output_name=name,
                sheet_names=sheet_names,
                create_zip=as_zip, cancel_event=self.cancel, overwrite_callback=overwrite,
                log_callback=lambda line: self.events.put(("log", line)),
                progress_callback=lambda done, total: self.events.put(("progress", (done, total))),
            )
            self.events.put(("done", (result, output)))
        except Exception as exc:
            self.events.put(("error", str(exc)))

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get_nowait()
            if kind == "log":
                self.write_log(value)
            elif kind == "progress":
                done, total = value
                self.progress["value"] = 100 * done / total
                if not self.cancel.is_set():
                    self.status.set(f"変換中　{done} / {total} シート")
            elif kind == "overwrite":
                path, response = value
                answer = None if self.cancel.is_set() else messagebox.askyesnocancel(
                    "同名ファイルがあります",
                    f"{path.name}\n\nはい：上書き　いいえ：スキップ　キャンセル：変換を停止",
                    parent=self.root,
                )
                response.put(answer)
            elif kind == "done":
                result, output = value
                self.busy = False
                count = result["converted"]
                self.completed_output = output if count else None
                if result["cancelled"]:
                    self.status.set(f"変換を中止しました。作成済み {count} 件")
                else:
                    self.status.set(f"完了　作成 {count} 件 ／ スキップ {result['skipped']} 件")
                self.update_controls()
            elif kind == "error":
                self.busy = False
                self.status.set("変換できませんでした。ログを確認してください。")
                self.write_log(value)
                if not self.details_shown:
                    self.toggle_details()
                self.update_controls()
        self.root.after(50, self.poll)

    def request_cancel(self):
        self.cancel.set()
        self.cancel_button.configure(state="disabled")
        self.status.set("変換を停止しています…")

    def open_output(self):
        if self.completed_output:
            try:
                os.startfile(self.completed_output)
            except OSError as exc:
                messagebox.showerror("出力フォルダ", str(exc), parent=self.root)

    def close(self):
        if self.busy:
            self.request_cancel()
        else:
            self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    ConverterWindow(root)
    root.mainloop()

#!/usr/bin/env python3
"""Giao diện đồ họa (Tkinter) cho MS Rewards Auto Farmer."""

import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

import ms_rewards_farmer as farmer


def format_cache_badge(cache):
    if not isinstance(cache, dict):
        return ""
    parts = []
    if cache.get("pc_limit") and cache.get("pc_points") is not None:
        parts.append(f"PC {cache['pc_points']}/{cache['pc_limit']}")
    if cache.get("mobile_limit") and cache.get("mobile_points") is not None:
        parts.append(f"MB {cache['mobile_points']}/{cache['mobile_limit']}")
    if cache.get("daily_total") and cache.get("daily_completed") is not None:
        parts.append(f"DS {cache['daily_completed']}/{cache['daily_total']}")
    return " | ".join(parts)


def list_available_profiles(base_dir=None, browser="chrome"):
    target_dir = base_dir or farmer.get_default_profiles_dir(browser)
    profiles = farmer.discover_saved_profiles(target_dir)
    for item in profiles:
        cache = farmer.load_daily_profile_cache(item["profile_path"])
        item["quota_badge"] = format_cache_badge(cache)
    return profiles


def create_profile(name, base_dir=None, browser="chrome"):
    cleaned = (name or "").strip()
    if not cleaned:
        raise ValueError("Tên profile không được để trống.")
    target_dir = base_dir or farmer.get_default_profiles_dir(browser)
    folder_name = farmer.normalize_profile_folder_name(cleaned)
    profile_path = os.path.join(target_dir, folder_name)
    existed = os.path.isdir(profile_path)
    os.makedirs(profile_path, exist_ok=True)
    display_name = folder_name[len("profile_"):] if folder_name.lower().startswith("profile_") else folder_name
    return {
        "name": display_name,
        "profile_path": profile_path,
        "created": not existed,
    }


def rename_profile(old_name, new_name, base_dir=None, browser="chrome"):
    old_cleaned = (old_name or "").strip()
    new_cleaned = (new_name or "").strip()
    if not old_cleaned or not new_cleaned:
        raise ValueError("Tên profile cũ và mới không được để trống.")
    target_dir = os.path.abspath(base_dir or farmer.get_default_profiles_dir(browser))
    old_folder = farmer.normalize_profile_folder_name(old_cleaned)
    new_folder = farmer.normalize_profile_folder_name(new_cleaned)
    old_path = os.path.abspath(os.path.join(target_dir, old_folder))
    new_path = os.path.abspath(os.path.join(target_dir, new_folder))
    if (
        os.path.commonpath([target_dir, old_path]) != target_dir
        or os.path.commonpath([target_dir, new_path]) != target_dir
        or old_path == target_dir
        or new_path == target_dir
    ):
        raise ValueError("Đường dẫn profile không hợp lệ.")
    if not os.path.isdir(old_path):
        raise ValueError(f"Không tìm thấy profile '{old_cleaned}'.")
    if old_path == new_path:
        display_name = new_folder[len("profile_"):] if new_folder.lower().startswith("profile_") else new_folder
        return {"name": display_name, "profile_path": new_path}
    if os.path.exists(new_path):
        raise ValueError(f"Profile '{new_cleaned}' đã tồn tại.")
    os.rename(old_path, new_path)
    display_name = new_folder[len("profile_"):] if new_folder.lower().startswith("profile_") else new_folder
    return {"name": display_name, "profile_path": new_path}


def delete_profile(name, base_dir=None, browser="chrome"):
    cleaned = (name or "").strip()
    if not cleaned:
        raise ValueError("Tên profile không được để trống.")
    target_dir = os.path.abspath(base_dir or farmer.get_default_profiles_dir(browser))
    folder_name = farmer.normalize_profile_folder_name(cleaned)
    profile_path = os.path.abspath(os.path.join(target_dir, folder_name))
    if os.path.commonpath([target_dir, profile_path]) != target_dir or profile_path == target_dir:
        raise ValueError("Đường dẫn profile không hợp lệ.")
    if not os.path.isdir(profile_path):
        return False
    shutil.rmtree(profile_path)
    return True


def resolve_worker_python(executable, frozen=False):
    exe_str = str(executable)
    if frozen:
        return exe_str
    exe_path = Path(exe_str)
    if exe_path.name.lower() == "pythonw.exe":
        console_python = exe_path.with_name("python.exe")
        if console_python.is_file():
            return str(console_python)
    return exe_str


def terminate_process_tree(pid):
    if not pid:
        return
    if sys.platform.startswith("win"):
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def parse_quota_log_line(line):
    match = re.search(r"\[([^\]]+)\]\s+Hạn mức hôm nay:\s*PC\s+(\S+)\s*\|\s*Mobile\s+(\S+)(?:\s*\|\s*Daily Set:\s*(\d+/\d+))?", line or "")
    if not match:
        return None
    profile_name, pc_part, mob_part, ds_part = match.groups()
    badge = f"PC {pc_part} | MB {mob_part}"
    if ds_part:
        badge += f" | DS {ds_part}"
    return profile_name, badge


def build_farmer_command(
    python_executable,
    script_path,
    selected_profiles,
    mode="both",
    searches=40,
    interval=3.0,
    headless=False,
    login_only=False,
    check_quota=False,
    daily_set=True,
    frozen=False,
    stop_file=None,
    browser="chrome",
):
    profiles = [p.strip() for p in selected_profiles if p and p.strip()]
    if not profiles:
        raise ValueError("Vui lòng chọn ít nhất 1 profile để chạy.")
    if mode not in {"both", "pc", "mobile", "daily"}:
        raise ValueError("Chế độ chạy phải là both, pc, mobile hoặc daily.")
    if browser not in {"edge", "chrome"}:
        raise ValueError("Trình duyệt phải là edge hoặc chrome.")
    if searches <= 0:
        raise ValueError("Số lượt tìm kiếm phải lớn hơn 0.")
    if interval <= 0:
        raise ValueError("Thời gian nghỉ phải lớn hơn 0.")

    worker_exe = resolve_worker_python(python_executable, frozen=frozen)
    if frozen:
        cmd = [worker_exe, "--farmer-worker"]
    else:
        cmd = [worker_exe, "-u", str(script_path)]

    cmd.extend(["--profiles", *profiles])
    if browser != "edge":
        cmd.extend(["--browser", browser])
    if login_only:
        cmd.append("--login-only")
    elif check_quota:
        cmd.append("--check-quota")
    else:
        cmd.extend([
            "--mode",
            mode,
            "--searches",
            str(searches),
            "--interval",
            str(interval),
        ])
        if not daily_set and mode != "daily":
            cmd.append("--no-daily-set")
    if headless and not login_only:
        cmd.append("--headless")
    if stop_file:
        cmd.extend(["--stop-file", str(stop_file)])
    return cmd


def launch_gui():
    import tkinter as tk
    from tkinter import messagebox, scrolledtext, simpledialog, ttk

    class RewardsFarmerApp:
        def __init__(self, root):
            self.root = root
            self.root.title("MS Rewards Auto Farmer")
            self.root.geometry("880x660")
            self.root.minsize(740, 560)

            self.script_path = Path(__file__).resolve().parent / "ms_rewards_farmer.py"
            self.profile_vars = {}
            self.quota_cache = {}
            self.process = None
            self.stop_file = None
            self.force_kill_after_id = None
            self.log_queue = queue.Queue()
            self.stop_requested = False

            self.mode_var = tk.StringVar(value="both")
            self.searches_var = tk.StringVar(value="40")
            self.interval_var = tk.StringVar(value="3")
            self.daily_set_var = tk.BooleanVar(value=True)
            self.headless_var = tk.BooleanVar(value=False)
            self.status_var = tk.StringVar(value="Sẵn sàng")

            self._build_ui()
            self.refresh_profiles(select_all=True)
            self.root.protocol("WM_DELETE_WINDOW", self._on_close)
            self.root.after(100, self._drain_log_queue)

        def _build_ui(self):
            container = ttk.Frame(self.root, padding=12)
            container.pack(fill="both", expand=True)

            top_frame = ttk.Frame(container)
            top_frame.pack(fill="x", pady=(0, 10))
            top_frame.columnconfigure(0, weight=3)
            top_frame.columnconfigure(1, weight=2)

            profile_card = ttk.LabelFrame(top_frame, text="Danh sách Profile (mặc định chọn tất cả)", padding=10)
            profile_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

            list_wrapper = ttk.Frame(profile_card)
            list_wrapper.pack(fill="both", expand=True)

            self.profile_canvas = tk.Canvas(list_wrapper, height=175, highlightthickness=0)
            scrollbar = ttk.Scrollbar(list_wrapper, orient="vertical", command=self.profile_canvas.yview)
            self.profile_list_frame = ttk.Frame(self.profile_canvas)
            self.profile_list_frame.bind(
                "<Configure>",
                lambda _e: self.profile_canvas.configure(scrollregion=self.profile_canvas.bbox("all")),
            )
            self.canvas_window = self.profile_canvas.create_window((0, 0), window=self.profile_list_frame, anchor="nw")
            self.profile_canvas.bind(
                "<Configure>",
                lambda e: self.profile_canvas.itemconfigure(self.canvas_window, width=e.width),
            )
            self.profile_canvas.configure(yscrollcommand=scrollbar.set)
            self.profile_canvas.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")

            sel_btns = ttk.Frame(profile_card)
            sel_btns.pack(fill="x", pady=(8, 4))
            ttk.Button(sel_btns, text="Chọn tất cả", command=self.select_all_profiles).pack(side="left", padx=(0, 4))
            ttk.Button(sel_btns, text="Bỏ chọn", command=self.deselect_all_profiles).pack(side="left", padx=(0, 4))
            ttk.Button(sel_btns, text="Làm mới", command=lambda: self.refresh_profiles(select_all=False)).pack(side="left")

            mgmt_btns = ttk.Frame(profile_card)
            mgmt_btns.pack(fill="x")
            ttk.Button(mgmt_btns, text="+ Thêm mới", command=self.add_profile_dialog).pack(side="left", padx=(0, 4))
            ttk.Button(mgmt_btns, text="Đăng nhập", command=self.login_selected_profiles).pack(side="left", padx=(0, 4))
            ttk.Button(mgmt_btns, text="Đổi tên", command=self.rename_selected_profile).pack(side="left", padx=(0, 4))
            ttk.Button(mgmt_btns, text="Xoá", command=self.delete_selected_profiles).pack(side="left")

            opts_card = ttk.LabelFrame(top_frame, text="Tùy chọn chạy (Google Chrome)", padding=10)
            opts_card.grid(row=0, column=1, sticky="nsew")

            ttk.Label(opts_card, text="Chế độ tìm kiếm:").pack(anchor="w")
            for label, val in [
                ("Cả hai (PC 90đ + Mobile 60đ)", "both"),
                ("Chỉ PC (90 điểm)", "pc"),
                ("Chỉ Mobile (60 điểm)", "mobile"),
                ("Chỉ Daily Set (flyout)", "daily"),
            ]:
                ttk.Radiobutton(opts_card, text=label, value=val, variable=self.mode_var).pack(anchor="w", pady=1)

            grid_opts = ttk.Frame(opts_card)
            grid_opts.pack(fill="x", pady=(8, 4))
            ttk.Label(grid_opts, text="Số lượt tối đa / chế độ:").grid(row=0, column=0, sticky="w", pady=2)
            ttk.Spinbox(grid_opts, from_=1, to=100, textvariable=self.searches_var, width=8).grid(row=0, column=1, sticky="e", padx=(8, 0))
            ttk.Label(grid_opts, text="Nghỉ giữa lượt (giây):").grid(row=1, column=0, sticky="w", pady=2)
            ttk.Spinbox(grid_opts, from_=1, to=60, increment=0.5, textvariable=self.interval_var, width=8).grid(row=1, column=1, sticky="e", padx=(8, 0))

            ttk.Checkbutton(opts_card, text="Tự bấm Daily Set (+10/+30 trên flyout)", variable=self.daily_set_var).pack(anchor="w", pady=(4, 0))
            ttk.Checkbutton(opts_card, text="Chạy ẩn (Headless)", variable=self.headless_var).pack(anchor="w", pady=(2, 0))
            ttk.Label(
                opts_card,
                text=f"Thư mục profile: {farmer.get_default_profiles_dir('chrome')}",
                wraplength=310,
                foreground="#555555",
            ).pack(anchor="w", pady=(8, 0))

            action_bar = ttk.Frame(container)
            action_bar.pack(fill="x", pady=(0, 8))
            self.start_btn = tk.Button(
                action_bar,
                text="▶ Bắt đầu chạy",
                command=self.start_farming,
                bg="#107c41",
                fg="white",
                activebackground="#0b5c2f",
                activeforeground="white",
                relief="flat",
                padx=14,
                pady=6,
                font=("Segoe UI", 10, "bold"),
            )
            self.start_btn.pack(side="left", padx=(0, 6))

            self.check_btn = tk.Button(
                action_bar,
                text="📊 Kiểm tra điểm",
                command=self.check_quota,
                bg="#0078d4",
                fg="white",
                activebackground="#005a9e",
                activeforeground="white",
                relief="flat",
                padx=12,
                pady=6,
                font=("Segoe UI", 10, "bold"),
            )
            self.check_btn.pack(side="left", padx=(0, 6))

            self.stop_btn = tk.Button(
                action_bar,
                text="⏹ Dừng",
                command=self.stop_farming,
                bg="#c42b1c",
                fg="white",
                activebackground="#982014",
                activeforeground="white",
                relief="flat",
                padx=12,
                pady=6,
                state="disabled",
                font=("Segoe UI", 10, "bold"),
            )
            self.stop_btn.pack(side="left", padx=(0, 6))

            ttk.Button(action_bar, text="📄 Mở Report", command=self.open_last_report).pack(side="left", padx=(0, 6))
            ttk.Button(action_bar, text="Xoá log", command=self.clear_logs).pack(side="left")
            ttk.Label(action_bar, textvariable=self.status_var).pack(side="right")

            log_card = ttk.LabelFrame(container, text="Nhật ký chạy trực tiếp", padding=8)
            log_card.pack(fill="both", expand=True)
            self.log_text = scrolledtext.ScrolledText(
                log_card,
                state="disabled",
                wrap="word",
                bg="#18181b",
                fg="#e4e4e7",
                insertbackground="#e4e4e7",
                font=("Consolas", 9) if sys.platform.startswith("win") else ("Monospace", 9),
            )
            self.log_text.pack(fill="both", expand=True)

        def refresh_profiles(self, select_all=False, ensure_checked=None):
            previous = {name: var.get() for name, var in self.profile_vars.items()}
            for widget in self.profile_list_frame.winfo_children():
                widget.destroy()
            self.profile_vars.clear()

            profiles = list_available_profiles(browser="chrome")
            ensure_set = set(ensure_checked or [])
            if not profiles:
                ttk.Label(
                    self.profile_list_frame,
                    text="Chưa có profile nào.\nHãy bấm '+ Thêm mới' để tạo.",
                    foreground="#666666",
                ).pack(anchor="w", pady=8, padx=4)
            else:
                for item in profiles:
                    name = item["name"]
                    checked = True if (select_all or name in ensure_set) else previous.get(name, True)
                    var = tk.BooleanVar(value=checked)
                    var.trace_add("write", lambda *_args: self._update_selection_status())
                    self.profile_vars[name] = var
                    disk_badge = item.get("quota_badge") or ""
                    if disk_badge:
                        self.quota_cache[name] = disk_badge
                    badge_text = self.quota_cache.get(name) or ""
                    badge = f" — {badge_text}" if badge_text else ""
                    cb = ttk.Checkbutton(
                        self.profile_list_frame,
                        text=f"Profile {name}  ({os.path.basename(item['profile_path'])}){badge}",
                        variable=var,
                    )
                    cb.pack(anchor="w", pady=2, padx=4)

            self._update_selection_status()

        def _get_selected_profiles(self):
            return [name for name, var in self.profile_vars.items() if var.get()]

        def _update_selection_status(self):
            if self.process is not None:
                return
            total = len(self.profile_vars)
            selected = len(self._get_selected_profiles())
            self.status_var.set(f"Sẵn sàng | Đã chọn {selected}/{total} profile")

        def select_all_profiles(self):
            for var in self.profile_vars.values():
                var.set(True)

        def deselect_all_profiles(self):
            for var in self.profile_vars.values():
                var.set(False)

        def _build_cmd(self, selected_profiles, **kwargs):
            return build_farmer_command(
                python_executable=sys.executable,
                script_path=self.script_path,
                selected_profiles=selected_profiles,
                frozen=getattr(sys, "frozen", False),
                browser="chrome",
                **kwargs,
            )

        def add_profile_dialog(self):
            if self.process is not None:
                messagebox.showinfo("Đang chạy", "Vui lòng đợi hoặc bấm Dừng trước khi thêm profile.")
                return
            name = simpledialog.askstring(
                "Thêm profile mới",
                "Nhập số hoặc tên profile mới (VD: 1, 2, 3, acc_phu):",
                parent=self.root,
            )
            if name is None:
                return
            try:
                info = create_profile(name, browser="chrome")
            except ValueError as exc:
                messagebox.showerror("Tên không hợp lệ", str(exc))
                return

            self.refresh_profiles(select_all=False, ensure_checked=[info["name"]])
            status = "Đã tạo mới" if info["created"] else "Profile đã tồn tại"
            self._append_log(f"📁 {status}: {info['name']} ({info['profile_path']})\n")
            if messagebox.askyesno(
                "Đăng nhập ngay?",
                f"{status} profile '{info['name']}'.\nBạn có muốn mở Chrome để đăng nhập tài khoản Microsoft trên Bing ngay không?",
            ):
                self._launch_command(
                    self._build_cmd([info["name"]], login_only=True),
                    label=f"Đang mở đăng nhập profile '{info['name']}'...",
                )

        def login_selected_profiles(self):
            selected = self._get_selected_profiles()
            if not selected:
                messagebox.showwarning("Chưa chọn profile", "Vui lòng chọn ít nhất 1 profile để đăng nhập.")
                return
            self._launch_command(
                self._build_cmd(selected, login_only=True),
                label=f"Đang mở đăng nhập {len(selected)} profile...",
            )

        def rename_selected_profile(self):
            if self.process is not None:
                messagebox.showinfo("Đang chạy", "Vui lòng dừng tiến trình trước khi đổi tên profile.")
                return
            selected = self._get_selected_profiles()
            if len(selected) != 1:
                messagebox.showwarning("Chọn 1 profile", "Vui lòng chỉ tick chọn đúng 1 profile cần đổi tên.")
                return
            old_name = selected[0]
            new_name = simpledialog.askstring(
                "Đổi tên profile",
                f"Nhập tên mới cho profile '{old_name}':",
                initialvalue=old_name,
                parent=self.root,
            )
            if new_name is None:
                return
            try:
                info = rename_profile(old_name, new_name, browser="chrome")
            except ValueError as exc:
                messagebox.showerror("Không thể đổi tên", str(exc))
                return
            self._append_log(f"✏️ Đã đổi tên profile: {old_name} -> {info['name']}\n")
            self.refresh_profiles(select_all=False, ensure_checked=[info["name"]])

        def delete_selected_profiles(self):
            if self.process is not None:
                messagebox.showinfo("Đang chạy", "Vui lòng dừng tiến trình trước khi xoá profile.")
                return
            selected = self._get_selected_profiles()
            if not selected:
                messagebox.showwarning("Chưa chọn profile", "Vui lòng tick chọn profile cần xoá.")
                return
            joined = ", ".join(selected)
            if not messagebox.askyesno(
                "Xác nhận xoá",
                f"Bạn có chắc muốn xoá dữ liệu đăng nhập của các profile: {joined}?",
            ):
                return
            for name in selected:
                if delete_profile(name, browser="chrome"):
                    self._append_log(f"🗑 Đã xoá profile: {name}\n")
            self.refresh_profiles(select_all=False)

        def start_farming(self):
            selected = self._get_selected_profiles()
            try:
                searches = int(self.searches_var.get().strip())
                interval = float(self.interval_var.get().strip())
                cmd = self._build_cmd(
                    selected,
                    mode=self.mode_var.get(),
                    searches=searches,
                    interval=interval,
                    headless=self.headless_var.get(),
                    daily_set=self.daily_set_var.get(),
                    login_only=False,
                )
            except ValueError as exc:
                messagebox.showwarning("Thông số chưa hợp lệ", str(exc))
                return

            self._launch_command(cmd, label=f"Đang chạy {len(selected)} profile ({self.mode_var.get().upper()})...")

        def check_quota(self):
            selected = self._get_selected_profiles()
            try:
                cmd = self._build_cmd(
                    selected,
                    headless=self.headless_var.get(),
                    check_quota=True,
                )
            except ValueError as exc:
                messagebox.showwarning("Chưa chọn profile", str(exc))
                return
            self._launch_command(cmd, label=f"Đang kiểm tra hạn mức {len(selected)} profile...")

        def _launch_command(self, cmd, label):
            if self.process is not None:
                messagebox.showinfo("Đang chạy", "Một phiên chạy đang hoạt động.")
                return

            self.stop_requested = False
            self.stop_file = os.path.join(
                tempfile.gettempdir(),
                f"ms_rewards_stop_{os.getpid()}_{int(time.time() * 1000)}.flag",
            )
            self._remove_stop_file()
            cmd_with_stop = [*cmd, "--stop-file", self.stop_file]

            self.start_btn.configure(state="disabled")
            self.check_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.status_var.set(label)
            self._append_log(f"\n▶ Chạy lệnh: {' '.join(cmd_with_stop)}\n")

            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env["PYTHONUNBUFFERED"] = "1"

            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0

            def worker():
                exit_code = 1
                try:
                    self.process = subprocess.Popen(
                        cmd_with_stop,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        bufsize=1,
                        env=env,
                        creationflags=creationflags,
                    )
                    for line in self.process.stdout:
                        self.log_queue.put(("log", line))
                    exit_code = self.process.wait()
                except Exception as exc:
                    self.log_queue.put(("log", f"\n❌ Lỗi khởi chạy: {exc}\n"))
                finally:
                    self.log_queue.put(("done", exit_code))

            threading.Thread(target=worker, daemon=True).start()

        def _remove_stop_file(self):
            if not self.stop_file:
                return
            try:
                if os.path.exists(self.stop_file):
                    os.remove(self.stop_file)
            except OSError:
                pass

        def _write_stop_file(self):
            if not self.stop_file:
                return
            try:
                Path(self.stop_file).write_text("stop", encoding="utf-8")
            except OSError:
                pass

        def _force_stop_process(self):
            self.force_kill_after_id = None
            proc = self.process
            if proc is None or proc.poll() is not None:
                return
            self._append_log("\n⚠️ Tiến trình chưa tự thoát, đang buộc đóng toàn bộ cây tiến trình...\n")
            terminate_process_tree(proc.pid)
            try:
                if proc.stdout:
                    proc.stdout.close()
            except OSError:
                pass

        def stop_farming(self):
            if self.process is None:
                return
            self.stop_requested = True
            self.stop_btn.configure(state="disabled")
            self.status_var.set("Đang dừng...")
            self._append_log("\n⏹ Đang dừng tiến trình và đóng trình duyệt...\n")
            self._write_stop_file()
            if self.force_kill_after_id is not None:
                self.root.after_cancel(self.force_kill_after_id)
            self.force_kill_after_id = self.root.after(4000, self._force_stop_process)

        def clear_logs(self):
            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.configure(state="disabled")

        def open_last_report(self):
            report_path = Path(farmer.DEFAULT_REPORTS_DIR) / "last_report.html"
            if not report_path.is_file():
                messagebox.showinfo("Chưa có báo cáo", f"Chưa tìm thấy báo cáo tại:\n{report_path}\nHãy chạy ít nhất 1 lượt để tạo báo cáo.")
                return
            webbrowser.open(report_path.as_uri())

        def _append_log(self, text):
            self.log_text.configure(state="normal")
            self.log_text.insert("end", text)
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

        def _drain_log_queue(self):
            try:
                while True:
                    kind, payload = self.log_queue.get_nowait()
                    if kind == "log":
                        self._append_log(payload)
                        parsed_quota = parse_quota_log_line(payload)
                        if parsed_quota:
                            self.quota_cache[parsed_quota[0]] = parsed_quota[1]
                    elif kind == "done":
                        if self.force_kill_after_id is not None:
                            self.root.after_cancel(self.force_kill_after_id)
                            self.force_kill_after_id = None
                        self._remove_stop_file()
                        self.stop_file = None
                        self.process = None
                        self.start_btn.configure(state="normal")
                        self.check_btn.configure(state="normal")
                        self.stop_btn.configure(state="disabled")
                        if self.stop_requested:
                            self._append_log("\n👋 Đã dừng theo yêu cầu.\n")
                        else:
                            self._append_log(f"\n🏁 Kết thúc (mã thoát: {payload}).\n")
                        self.refresh_profiles(select_all=False)
            except queue.Empty:
                pass
            self.root.after(100, self._drain_log_queue)

        def _on_close(self):
            if self.process is not None:
                if not messagebox.askyesno("Đang chạy", "Tiến trình đang chạy. Bạn có muốn dừng và thoát không?"):
                    return
                self._write_stop_file()
                terminate_process_tree(self.process.pid)
                self._remove_stop_file()
            self.root.destroy()

    root = tk.Tk()
    RewardsFarmerApp(root)
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--farmer-worker":
        sys.argv = [sys.argv[0], *sys.argv[2:]]
        sys.exit(farmer.main())
    launch_gui()

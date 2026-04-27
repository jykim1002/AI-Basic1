import tkinter as tk
from tkinter import ttk, messagebox
import psutil
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from datetime import datetime

class ProcessMonitorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Windows 프로세스 모니터 프로그램")
        self.root.geometry("1000x800")
        
        # 그래프용 최근 60초 데이터 저장 리스트
        self.cpu_history = [0] * 60
        self.ram_history = [0] * 60
        
        # 정확한 CPU 사용량 계산을 위해 프로세스 객체를 유지하는 캐시
        self.process_cache = {}
        # CPU 논리 코어 수 (psutil.cpu_percent 환산용)
        self.core_count = psutil.cpu_count() or 1
        
        # 목록 정렬 기준 초기화 (기본값: CPU 사용량 내림차순)
        self.sort_col = "cpu"
        self.sort_desc = True

        # 화면 UI 구성
        self.setup_ui()
        
        self.log_event("프로세스 모니터 프로그램을 시작했습니다.")
        
        # 2초마다 데이터 갱신 시작
        self.update_data()
        
    def setup_ui(self):
        """프로그램의 전체 UI 구조를 생성합니다."""
        # 깔끔한 디자인을 위해 clam 테마 사용
        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
            
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # ==========================================
        # 1. 상단: 그래프 영역
        # ==========================================
        graph_frame = ttk.LabelFrame(main_frame, text="시스템 전체 리소스 현황 (실시간)", padding=5)
        graph_frame.pack(fill=tk.X, pady=(0, 10))
        
        # matplotlib Figure 생성 (pyplot 대신 객체 지향 방식 사용)
        self.fig = Figure(figsize=(8, 2.5), dpi=100)
        self.ax_cpu = self.fig.add_subplot(121)
        self.ax_ram = self.fig.add_subplot(122)
        self.fig.tight_layout(pad=2.0)
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=graph_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        
        # ==========================================
        # 2. 중간: 컨트롤 영역 (검색창, 종료 버튼)
        # ==========================================
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(control_frame, text="프로세스 검색 (이름):").pack(side=tk.LEFT, padx=(0, 5))
        
        # 검색어 변수 (글자가 바뀔 때마다 on_search 함수 실행)
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self.on_search) 
        
        search_entry = ttk.Entry(control_frame, textvariable=self.search_var, width=35)
        search_entry.pack(side=tk.LEFT)
        
        kill_btn = ttk.Button(control_frame, text="선택한 프로세스 강제 종료", command=self.kill_selected_process)
        kill_btn.pack(side=tk.RIGHT)
        
        # ==========================================
        # 3. 중간: 프로세스 목록 영역 (표)
        # ==========================================
        list_frame = ttk.Frame(main_frame)
        list_frame.pack(fill=tk.BOTH, expand=True)
        
        columns = ("name", "pid", "cpu", "mem")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", selectmode="browse")
        
        # 각 열 제목 설정 (클릭 시 정렬되도록 command 연결)
        self.tree.heading("name", text="프로세스 이름", command=lambda: self.sort_treeview("name"))
        self.tree.heading("pid", text="PID", command=lambda: self.sort_treeview("pid"))
        self.tree.heading("cpu", text="CPU 사용량 (%)", command=lambda: self.sort_treeview("cpu"))
        self.tree.heading("mem", text="메모리 사용량 (MB)", command=lambda: self.sort_treeview("mem"))
        
        # 각 열의 너비 및 정렬 설정
        self.tree.column("name", width=350)
        self.tree.column("pid", width=100, anchor=tk.CENTER)
        self.tree.column("cpu", width=120, anchor=tk.E)
        self.tree.column("mem", width=120, anchor=tk.E)
        
        # 스크롤바 추가
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 중요! 자원 과다 소모 프로세스를 강조하기 위한 색상 태그 (연한 빨간색)
        self.tree.tag_configure('danger', background='#ffcccc')
        
        # ==========================================
        # 4. 하단: 로그 영역
        # ==========================================
        log_frame = ttk.LabelFrame(main_frame, text="프로그램 실행 로그", padding=5)
        log_frame.pack(fill=tk.X, pady=(10, 0))
        
        # 읽기 전용 텍스트 위젯
        self.log_text = tk.Text(log_frame, height=6, state=tk.DISABLED, bg="#f9f9f9")
        self.log_text.pack(fill=tk.X)

    def on_search(self, *args):
        """검색창에 글자가 입력될 때마다 호출되어 목록을 갱신합니다."""
        self.refresh_process_list()

    def log_event(self, message):
        """하단 로그 창에 시간과 함께 메시지를 기록합니다."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_msg = f"[{now}] {message}\n"
        
        # 텍스트 위젯을 잠시 활성화하여 글을 쓰고 다시 잠금
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, log_msg)
        self.log_text.see(tk.END) # 항상 맨 아래(최신 로그)로 스크롤
        self.log_text.config(state=tk.DISABLED)

    def update_data(self):
        """주기적(2초마다)으로 시스템 데이터와 프로세스 목록을 갱신합니다."""
        # --- 그래프 데이터 갱신 ---
        cpu_percent = psutil.cpu_percent()
        ram_percent = psutil.virtual_memory().percent
        
        # 오래된 데이터를 빼고 새 데이터를 넣음
        self.cpu_history.pop(0)
        self.cpu_history.append(cpu_percent)
        self.ram_history.pop(0)
        self.ram_history.append(ram_percent)
        
        self.update_graphs()
        
        # --- 프로세스 목록 갱신 ---
        self.refresh_process_list()
        
        # 2000ms(2초) 후에 자기 자신을 다시 호출하여 루프를 생성
        self.root.after(2000, self.update_data)
        
    def update_graphs(self):
        """실시간 그래프의 선형을 새로 그립니다."""
        self.ax_cpu.clear()
        self.ax_cpu.set_title("Total CPU Usage (%)")
        self.ax_cpu.set_ylim(0, 100)
        self.ax_cpu.plot(self.cpu_history, color='royalblue')
        self.ax_cpu.fill_between(range(len(self.cpu_history)), self.cpu_history, color='royalblue', alpha=0.3)
        
        self.ax_ram.clear()
        self.ax_ram.set_title("Total RAM Usage (%)")
        self.ax_ram.set_ylim(0, 100)
        self.ax_ram.plot(self.ram_history, color='seagreen')
        self.ax_ram.fill_between(range(len(self.ram_history)), self.ram_history, color='seagreen', alpha=0.3)
        
        self.canvas.draw()
        
    def refresh_process_list(self):
        """실행 중인 프로세스 목록을 수집하여 표(Treeview)에 반영합니다."""
        search_keyword = self.search_var.get().lower()
        current_pids = set()
        process_list = []
        
        # psutil로 프로세스 정보 수집 (최적화를 위해 필요한 정보만 가져옴)
        for p in psutil.process_iter(['pid', 'name', 'memory_info']):
            try:
                pid = p.info['pid']
                name = p.info['name'] or "Unknown"
                current_pids.add(pid)
                
                # 검색어가 포함되어 있지 않으면 건너뛰기
                if search_keyword and search_keyword not in name.lower():
                    continue
                
                # 정확한 CPU 사용량 계산을 위해 객체를 캐시(저장)하여 유지
                if pid not in self.process_cache:
                    self.process_cache[pid] = p
                    cpu = 0.0 # 처음 생성 시점에는 계산 불가
                else:
                    # 코어 수로 나누어 작업 관리자와 비슷한 수치로 변환
                    cpu = self.process_cache[pid].cpu_percent(interval=None) / self.core_count
                    
                # 메모리를 바이트에서 메가바이트(MB) 단위로 변환
                mem_mb = p.info['memory_info'].rss / (1024 * 1024)
                
                process_list.append((name, pid, cpu, mem_mb))
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                # 권한이 없거나 이미 종료된 프로세스는 무시
                continue
                
        # 종료된 프로세스를 캐시에서 삭제하여 메모리 누수 방지
        for old_pid in list(self.process_cache.keys()):
            if old_pid not in current_pids:
                del self.process_cache[old_pid]
                
        # 선택된 열 기준으로 정렬 수행
        col_idx = {"name": 0, "pid": 1, "cpu": 2, "mem": 3}[self.sort_col]
        process_list.sort(key=lambda x: x[col_idx], reverse=self.sort_desc)
        
        # 갱신 전, 사용자가 선택해둔 항목(PID)을 기억
        selected = self.tree.selection()
        selected_pid = None
        if selected:
            selected_pid = self.tree.item(selected[0], "values")[1]

        # 표의 기존 내용 모두 삭제
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        # 새 데이터 추가
        for name, pid, cpu, mem_mb in process_list:
            tags = ()
            # 주의: CPU가 10% 이상이거나 메모리가 500MB 이상이면 위험(danger) 태그 부여 (빨간색)
            if cpu >= 10.0 or mem_mb >= 500.0:
                tags = ('danger',)
                
            item_id = self.tree.insert("", tk.END, values=(name, str(pid), f"{cpu:.1f}", f"{mem_mb:.1f}"), tags=tags)
            
            # 이전에 선택했던 항목이라면 다시 포커스와 선택 상태를 유지
            if str(pid) == selected_pid:
                self.tree.selection_set(item_id)
                self.tree.focus(item_id)
            
    def sort_treeview(self, col):
        """특정 열 제목을 클릭했을 때 정렬 방식을 변경합니다."""
        # 같은 열을 또 클릭하면 오름차순/내림차순 토글
        if self.sort_col == col:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_col = col
            self.sort_desc = True # 새 열 클릭시 기본적으로 내림차순
            
        self.refresh_process_list()

    def kill_selected_process(self):
        """사용자가 선택한 프로세스를 강제 종료합니다."""
        selected_item = self.tree.selection()
        if not selected_item:
            messagebox.showwarning("알림", "종료할 프로세스를 먼저 목록에서 클릭하여 선택해주세요.")
            return
            
        item_values = self.tree.item(selected_item[0], "values")
        name = item_values[0]
        pid = int(item_values[1])
        
        # 사용자에게 재확인
        confirm = messagebox.askyesno(
            "프로세스 종료", 
            f"정말 '{name}' (PID: {pid}) 프로세스를 종료하시겠습니까?\n\n※ 시스템 중요 프로세스일 경우 컴퓨터가 비정상적으로 작동할 수 있습니다."
        )
        if not confirm:
            return
            
        try:
            # 지정된 PID로 프로세스 객체를 찾아 종료(terminate)
            p = psutil.Process(pid)
            p.terminate()
            p.wait(timeout=3) # 종료될 때까지 최대 3초 기다림
            
            self.log_event(f"성공: '{name}' 프로세스를 안전하게 종료했습니다. (PID: {pid})")
            messagebox.showinfo("성공", "프로세스가 성공적으로 종료되었습니다.")
            
            # 즉시 목록 반영
            self.refresh_process_list()
            
        except psutil.NoSuchProcess:
            msg = "프로세스를 찾을 수 없습니다. 이미 종료되었을 가능성이 높습니다."
            self.log_event(f"오류: {msg} (PID: {pid})")
            messagebox.showerror("오류", msg)
        except psutil.AccessDenied:
            msg = "프로세스 종료 권한이 부족합니다. 관리자 권한이 필요할 수 있습니다."
            self.log_event(f"오류: {msg} (PID: {pid})")
            messagebox.showerror("권한 부족", f"{msg}\n\n[해결 방법]\n1. 시스템 필수 프로세스인지 확인하세요.\n2. 프로그램을 종료 후 '관리자 권한으로 실행'해 보세요.")
        except Exception as e:
            msg = f"알 수 없는 오류 발생: {str(e)}"
            self.log_event(f"오류: {msg} (PID: {pid})")
            messagebox.showerror("시스템 오류", msg)

if __name__ == "__main__":
    root = tk.Tk()
    app = ProcessMonitorApp(root)
    root.mainloop()

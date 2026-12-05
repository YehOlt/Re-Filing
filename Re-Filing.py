import tkinter as tk
import webbrowser

README_URL = "https://github.com/YehOlt/Re-Filing/blob/main/README.md"

root = tk.Tk()
root.title("更新成功")
root.resizable(False, False)
root.configure(bg="#F5F6F8")

frame = tk.Frame(root, bg="#F5F6F8", padx=28, pady=24)
frame.pack(fill="both", expand=True)

tk.Label(frame, text="更新成功", bg="#F5F6F8", fg="#1F2329",
         font=("Microsoft YaHei UI", 16, "bold")).pack()
tk.Label(frame, text="Re-Filing v1.0.0 更新测试已完成。", bg="#F5F6F8", fg="#646A73",
         font=("Microsoft YaHei UI", 10)).pack(pady=(8, 18))
btn_row = tk.Frame(frame, bg="#F5F6F8")
btn_row.pack(pady=(0, 4))
tk.Button(btn_row, text="使用说明", width=12,
          command=lambda: webbrowser.open(README_URL)).pack(side="left", padx=(0, 8))
tk.Button(btn_row, text="关闭", width=12, command=root.destroy).pack(side="left")

root.update_idletasks()
w, h = root.winfo_reqwidth(), root.winfo_reqheight()
px = (root.winfo_screenwidth() - w) // 2
py = (root.winfo_screenheight() - h) // 2
root.geometry("%dx%d+%d+%d" % (w, h, px, py))
root.mainloop()

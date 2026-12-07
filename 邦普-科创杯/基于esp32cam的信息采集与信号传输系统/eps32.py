import tkinter as tk
from tkinter import ttk
import threading
import time
import sqlite3
import os
import cv2
from PIL import Image, ImageTk
import requests

BASE_URL = "http://192.168.4.1"
URL_SENSOR = f"{BASE_URL}/sensor"
URL_START = f"{BASE_URL}/start"
URL_STOP = f"{BASE_URL}/stop"
URL_VIDEO = f"{BASE_URL}/mjpeg/1"

SAVE_DIR = "video_file"
os.makedirs(SAVE_DIR, exist_ok=True)

is_recording = False
video_writer = None
current_video_path = ""
record_start_time = ""
global_frame_w = 0
global_frame_h = 0
tk_img_global = None
default_vid_w = 640
default_vid_h = 360

def init_database():
    conn = sqlite3.connect("device_db.db")
    cur = conn.cursor()
    cur.execute('''
    CREATE TABLE IF NOT EXISTS sensor_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        record_time TEXT,
        light INTEGER,
        dev_state TEXT
    )
    ''')
    cur.execute('''
    CREATE TABLE IF NOT EXISTS video_record (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        video_name TEXT,
        video_path TEXT,
        start_time TEXT,
        end_time TEXT,
        dev_state TEXT
    )
    ''')
    conn.commit()
    conn.close()

def insert_sensor_data(light, dev_state):
    conn = sqlite3.connect("device_db.db")
    cur = conn.cursor()
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT INTO sensor_log (record_time, light, dev_state) VALUES (?, ?, ?)",
                (now, light, dev_state))
    conn.commit()
    conn.close()

def insert_video_record(v_name, v_path, s_time, e_time, d_state):
    conn = sqlite3.connect("device_db.db")
    cur = conn.cursor()
    cur.execute('''
    INSERT INTO video_record (video_name, video_path, start_time, end_time, dev_state)
    VALUES (?, ?, ?, ?, ?)
    ''', (v_name, v_path, s_time, e_time, d_state))
    conn.commit()
    conn.close()

def load_video_list():
    conn = sqlite3.connect("device_db.db")
    cur = conn.cursor()
    cur.execute("SELECT id, video_name, video_path, start_time FROM video_record ORDER BY id DESC")
    data = cur.fetchall()
    conn.close()
    video_list.delete(*video_list.get_children())
    for row in data:
        video_list.insert("", "end", values=row)


root = tk.Tk()
root.title("ESP32-CAM 控制端")
root.geometry("700x600")


video_win = tk.Toplevel(root)
video_win.title("实时视频预览")
video_win.geometry(f"{default_vid_w}x{default_vid_h}")
video_label = tk.Label(video_win, bg="#222222", text="等待连接ESP32视频流", fg="white")
video_label.pack(fill=tk.BOTH, expand=True)

var_light = tk.StringVar(value="光敏状态：--")
var_dev = tk.StringVar(value="设备状态：--")
tk.Label(root, textvariable=var_light, font=("微软雅黑", 12)).pack(pady=4)
tk.Label(root, textvariable=var_dev, font=("微软雅黑", 12)).pack(pady=4)

frame_dev = tk.Frame(root)
frame_dev.pack(pady=8)

def cmd_start_dev():
    try:
        requests.get(URL_START, timeout=1.5)
        log_box.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] 下发指令：启动设备 WORK模式\n")
    except requests.exceptions.RequestException as e:
        log_box.insert(tk.END, f"【网络异常】设备连接失败：{str(e)}\n")
    log_box.see(tk.END)

def cmd_stop_dev():
    global is_recording
    if is_recording:
        stop_record()
        log_box.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] 下发休眠指令，自动终止当前录像\n")
    try:
        requests.get(URL_STOP, timeout=1.5)
        log_box.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] 下发指令：休眠设备 SLEEP模式\n")
    except requests.exceptions.RequestException as e:
        log_box.insert(tk.END, f"【网络异常】设备连接失败：{str(e)}\n")
    log_box.see(tk.END)

tk.Button(frame_dev, text="启动设备", command=cmd_start_dev, bg="#2ECC71", width=10).grid(row=0, column=0, padx=10)
tk.Button(frame_dev, text="休眠设备", command=cmd_stop_dev, bg="#2ECC71", width=10).grid(row=0, column=1, padx=10)

frame_record = tk.Frame(root)
frame_record.pack(pady=8)

def start_record(frame_width, frame_height):
    global is_recording, video_writer, current_video_path, record_start_time
    if is_recording:
        log_box.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] 提示：当前正在录像，无法重复开启\n")
        log_box.see(tk.END)
        return
    is_recording = True
    record_start_time = time.strftime("%Y-%m-%d %H:%M:%S")
    time_str = time.strftime("%Y%m%d_%H%M%S")
    video_name = f"video_{time_str}.mp4"
    current_video_path = os.path.join(SAVE_DIR, video_name)
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    video_writer = cv2.VideoWriter(current_video_path, fourcc, 15, (frame_width, frame_height))
    if not video_writer.isOpened():
        log_box.insert(tk.END, f"[{time_str}] 录像初始化失败，无法录制\n")
        is_recording = False
        video_writer = None
        return
    log_box.insert(tk.END, f"[{time_str}] 开始录像 → {video_name} 原始分辨率{frame_width}×{frame_height}\n")
    log_box.see(tk.END)

def stop_record():
    global is_recording, video_writer, current_video_path, record_start_time
    if not is_recording:
        log_box.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] 提示：当前无正在进行的录像\n")
        log_box.see(tk.END)
        return
    is_recording = False
    if video_writer:
        video_writer.release()
        video_writer = None
    end_t = time.strftime("%Y-%m-%d %H:%M:%S")
    dev_st = var_dev.get().split("：")[-1]
    video_name = os.path.basename(current_video_path)
    insert_video_record(video_name, current_video_path, record_start_time, end_t, dev_st)
    log_box.insert(tk.END, f"[{end_t}] 录像完成，文件已存入数据库，可重新开启录像\n")
    log_box.see(tk.END)
    load_video_list()

def start_recording_wrapper():
    global global_frame_w, global_frame_h
    if global_frame_w <= 0 or global_frame_h <= 0:
        log_box.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] 错误：暂无有效视频流，无法开启录像\n")
        log_box.see(tk.END)
        return
    start_record(global_frame_w, global_frame_h)


tk.Button(frame_record, text="开始录像", command=start_recording_wrapper, bg="#2ECC71", width=10).grid(row=0, column=0, padx=10)
tk.Button(frame_record, text="停止录像", command=stop_record, bg="#2ECC71", width=10).grid(row=0, column=1, padx=10)

tk.Label(root, text="历史录像（点击回放）", font=("微软雅黑",10)).pack(pady=5)
cols = ("id", "name", "path", "time")
video_list = ttk.Treeview(root, columns=cols, show="headings", height=6)
video_list.heading("id", text="编号")
video_list.heading("name", text="文件名")
video_list.heading("path", text="存储路径")
video_list.heading("time", text="录制时间")
video_list.column("id", width=50)
video_list.column("name", width=180)
video_list.column("path", width=220)
video_list.column("time", width=150)
video_list.pack(fill=tk.X, padx=10)

def play_video(event):
    select = video_list.selection()
    if not select:
        return
    item = video_list.item(select[0])
    path = item["values"][2]
    if os.path.exists(path):
        os.startfile(path)
        log_box.insert(tk.END, f"回放视频：{os.path.basename(path)}\n")
    else:
        log_box.insert(tk.END, "【警告】视频文件已删除\n")
    log_box.see(tk.END)

video_list.bind("<<TreeviewSelect>>", play_video)

tk.Label(root, text="运行日志").pack(pady=5)
log_box = tk.Text(root, height=6, width=80)
log_box.pack()

def video_loop():
    global video_writer, is_recording, global_frame_w, global_frame_h, tk_img_global
    cap = cv2.VideoCapture(URL_VIDEO)
    while True:
        ret, frame = cap.read()
        if not ret:
            log_box.insert(tk.END, "【视频流掉线检测】流中断，执行重连\n")
            log_box.see(tk.END)
            if is_recording:
                stop_record()
                log_box.insert(tk.END, "【掉线保护】录像强制终止，已完整保存当前片段\n")
                log_box.see(tk.END)
            global_frame_w = 0
            global_frame_h = 0
            video_win.geometry(f"{default_vid_w}x{default_vid_h}")
            cap.release()
            time.sleep(1)
            cap = cv2.VideoCapture(URL_VIDEO)
            continue
        h, w = frame.shape[:2]
        global_frame_w = w
        global_frame_h = h
        if is_recording and video_writer and video_writer.isOpened():
            video_writer.write(frame)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(frame_rgb)
        tk_img_global = ImageTk.PhotoImage(image=img)
        video_label.config(image=tk_img_global)
        video_win.geometry(f"{w}x{h}")
        time.sleep(0.03)

def sensor_loop():
    while True:
        try:
            res = requests.get(URL_SENSOR, timeout=1.2)
            data = res.json()
            light = data["light"]
            dev_state = data["state"]
            light_text = "有光照" if light == 0 else "无光照"
            var_light.set(f"光敏状态：{light_text}")
            var_dev.set(f"设备状态：{dev_state}")
            insert_sensor_data(light, dev_state)
        except requests.exceptions.RequestException:
            var_light.set("光敏：设备离线")
            var_dev.set("设备：离线")
        time.sleep(2)

def on_closing():
    global is_recording, video_writer
    if is_recording:
        stop_record()
    video_win.destroy()
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_closing)

if __name__ == "__main__":
    init_database()
    load_video_list()
    threading.Thread(target=video_loop, daemon=True).start()
    threading.Thread(target=sensor_loop, daemon=True).start()
    root.mainloop()
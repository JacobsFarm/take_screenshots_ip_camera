"""
Private mask editor (customtkinter GUI).

For each camera you can draw one or more black shapes ("private masks") over the
parts of the fixed camera view you do NOT want to share. Shapes are polygons made
of points and are stored per camera in settings/masks.json as normalized
coordinates (0..1), so they work regardless of the image resolution. Use
export_masked.py afterwards to burn the black shapes into exported copies.

How to use:
  1. python mask_editor.py
  2. Pick a camera from the dropdown.
  3. Load a frame:  "Grab from camera" (live RTSP) or "Load image..." (a file),
     or the newest saved image is loaded automatically if available.
  4. Click to place the points of a polygon. Double-click to finish the shape.
     Right-click inside a finished shape to delete it (or right-click while
     drawing to remove the last point). "Clear all" removes all shapes.
  5. "Save" writes everything to settings/masks.json.

Requires: customtkinter, pillow, opencv-python
  pip install customtkinter pillow opencv-python
"""

import os

# RTSP over TCP so grabbing a live frame does not get corrupted (see collector).
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000")
os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "8")

import sys
import json

# ========================================
# SETTINGS - EDIT HERE
# ========================================

CONFIG_PATH = "settings/config.json"
MASKS_PATH = "settings/masks.json"

# Maximum size (pixels) the preview image is scaled to fit in the window.
MAX_DISPLAY_W = 960
MAX_DISPLAY_H = 540

# How many frames to read when grabbing from a camera (skips corrupt first frames).
GRAB_WARMUP_FRAMES = 5

# ========================================
# SCRIPT CODE
# ========================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}

try:
    import cv2
    import customtkinter as ctk
    from PIL import Image, ImageTk
    import tkinter as tk
    from tkinter import filedialog, messagebox
except ImportError as e:
    print(f"❌ Missing dependency: {e.name}")
    print("   Install with: pip install customtkinter pillow opencv-python")
    sys.exit(1)


def resolve(path):
    return path if os.path.isabs(path) else os.path.join(SCRIPT_DIR, path)


def load_config():
    path = resolve(CONFIG_PATH)
    if not os.path.exists(path):
        print(f"❌ Config not found: {path}")
        sys.exit(1)
    with open(path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg.setdefault("project_name", "project")
    cfg.setdefault("data_folder", "data")
    cfg.setdefault("cameras", [])
    return cfg


def load_masks():
    path = resolve(MASKS_PATH)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_masks(masks):
    path = resolve(MASKS_PATH)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(masks, f, indent=4)


def find_latest_image(data_folder, project, camera):
    """Newest saved image for this camera, or None."""
    prefix = f"{project}_{camera}_"
    best, best_mtime = None, -1
    for dirpath, _dirs, files in os.walk(data_folder):
        for name in files:
            if name.startswith(prefix) and os.path.splitext(name)[1].lower() in IMAGE_EXTS:
                p = os.path.join(dirpath, name)
                m = os.path.getmtime(p)
                if m > best_mtime:
                    best, best_mtime = p, m
    return best


def grab_frame(rtsp_url):
    """Grab a single frame from an RTSP stream (BGR numpy array) or None."""
    cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    frame = None
    for _ in range(GRAB_WARMUP_FRAMES):
        ret, f = cap.read()
        if ret and f is not None:
            frame = f
    cap.release()
    return frame


class MaskEditor(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Private Mask Editor")
        self.geometry("1200x700")

        self.cfg = load_config()
        self.project = self.cfg["project_name"]
        self.data_folder = resolve(self.cfg["data_folder"])
        self.cameras = [c["name"] for c in self.cfg["cameras"]]
        self.cam_url = {c["name"]: c["rtsp_stream"] for c in self.cfg["cameras"]}

        # masks[camera] = list of polygons; each polygon = list of [x, y] points
        # in normalized coordinates (0..1)
        self.masks = load_masks()
        for cam in self.cameras:
            self.masks.setdefault(cam, [])

        self.cv_image = None       # current BGR frame
        self.photo = None          # PhotoImage on the canvas
        self.disp_w = self.disp_h = 0
        self.current = []          # points of the polygon being drawn (normalized)

        self._build_ui()

        if self.cameras:
            self.cam_var.set(self.cameras[0])
            self.on_camera_change(self.cameras[0])

    # ---------- UI ----------
    def _build_ui(self):
        ctk.set_appearance_mode("dark")

        sidebar = ctk.CTkFrame(self, width=220)
        sidebar.pack(side="left", fill="y", padx=10, pady=10)

        ctk.CTkLabel(sidebar, text="Camera").pack(pady=(10, 0))
        self.cam_var = ctk.StringVar()
        self.cam_menu = ctk.CTkOptionMenu(
            sidebar, variable=self.cam_var,
            values=self.cameras or ["(no cameras)"],
            command=self.on_camera_change,
        )
        self.cam_menu.pack(pady=5, padx=10, fill="x")

        ctk.CTkButton(sidebar, text="Grab from camera", command=self.on_grab).pack(pady=5, padx=10, fill="x")
        ctk.CTkButton(sidebar, text="Load image...", command=self.on_load_file).pack(pady=5, padx=10, fill="x")

        ctk.CTkLabel(sidebar, text="Shapes").pack(pady=(20, 0))
        ctk.CTkButton(sidebar, text="Undo last point/shape", command=self.on_undo).pack(pady=5, padx=10, fill="x")
        ctk.CTkButton(sidebar, text="Clear all", command=self.on_clear).pack(pady=5, padx=10, fill="x")

        ctk.CTkButton(sidebar, text="Save", fg_color="#2e7d32",
                      hover_color="#1b5e20", command=self.on_save).pack(pady=(20, 5), padx=10, fill="x")

        self.info = ctk.CTkLabel(sidebar, text="", wraplength=200, justify="left")
        self.info.pack(pady=10, padx=10)

        ctk.CTkLabel(sidebar,
                     text="Click = add point\nDouble-click = finish shape\n"
                          "Right-click shape = delete\nEsc = cancel current shape",
                     text_color="gray", justify="left").pack(side="bottom", pady=10)

        # Canvas for the image (plain tk canvas inside the ctk window)
        canvas_frame = ctk.CTkFrame(self)
        canvas_frame.pack(side="right", fill="both", expand=True, padx=10, pady=10)
        self.canvas = tk.Canvas(canvas_frame, bg="#1a1a1a", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Double-Button-1>", self.on_double)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.bind("<Escape>", lambda e: self.cancel_current())

    # ---------- camera / image loading ----------
    def on_camera_change(self, camera):
        self.current = []
        img = find_latest_image(self.data_folder, self.project, camera)
        if img:
            self.cv_image = cv2.imread(img)
            self._show_image(f"Loaded latest saved image for '{camera}'.")
        else:
            self.cv_image = None
            self.canvas.delete("all")
            self._set_info(f"No saved image for '{camera}'. Use 'Grab from camera'.")

    def on_grab(self):
        camera = self.cam_var.get()
        url = self.cam_url.get(camera)
        if not url:
            return
        self._set_info(f"Grabbing frame from '{camera}'...")
        self.update()
        frame = grab_frame(url)
        if frame is None:
            messagebox.showerror("Grab failed", f"Could not grab a frame from '{camera}'.\nCheck the camera and network.")
            self._set_info("Grab failed.")
            return
        self.cv_image = frame
        self._show_image(f"Grabbed live frame from '{camera}'.")

    def on_load_file(self):
        path = filedialog.askopenfilename(
            title="Select an image",
            initialdir=self.data_folder,
            filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp"), ("All files", "*.*")],
        )
        if not path:
            return
        self.cv_image = cv2.imread(path)
        if self.cv_image is None:
            messagebox.showerror("Load failed", "Could not read that image.")
            return
        self._show_image(f"Loaded {os.path.basename(path)}")

    def _show_image(self, info=""):
        self.current = []
        h, w = self.cv_image.shape[:2]
        scale = min(MAX_DISPLAY_W / w, MAX_DISPLAY_H / h, 1.0)
        self.disp_w, self.disp_h = int(w * scale), int(h * scale)
        rgb = cv2.cvtColor(self.cv_image, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb).resize((self.disp_w, self.disp_h))
        self.photo = ImageTk.PhotoImage(pil)
        self.canvas.config(width=self.disp_w, height=self.disp_h)
        self.redraw()
        if info:
            self._set_info(info)

    # ---------- drawing ----------
    def _polys(self):
        return self.masks[self.cam_var.get()]

    def denorm_pt(self, p):
        return (p[0] * self.disp_w, p[1] * self.disp_h)

    def redraw(self, cursor=None):
        self.canvas.delete("all")
        if self.photo is not None:
            self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        # Finished polygons
        for poly in self._polys():
            pts = [self.denorm_pt(p) for p in poly]
            if len(pts) >= 3:
                flat = [c for xy in pts for c in xy]
                self.canvas.create_polygon(*flat, fill="black", stipple="gray50",
                                           outline="red", width=2)
        # Polygon currently being drawn
        if self.current:
            pts = [self.denorm_pt(p) for p in self.current]
            line_pts = pts + [cursor] if cursor is not None else pts
            for i in range(len(line_pts) - 1):
                self.canvas.create_line(*line_pts[i], *line_pts[i + 1],
                                        fill="yellow", width=2)
            for (x, y) in pts:
                self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4,
                                        fill="yellow", outline="black")
        self._update_count()

    def on_click(self, event):
        if self.cv_image is None:
            return
        clamp = lambda v: max(0.0, min(1.0, v))
        self.current.append([clamp(event.x / self.disp_w), clamp(event.y / self.disp_h)])
        self.redraw()

    def on_double(self, event):
        # The double-click's first press already added a duplicate point; drop it.
        if len(self.current) >= 2 and self._close(self.current[-1], self.current[-2]):
            self.current.pop()
        if len(self.current) >= 3:
            self._polys().append(list(self.current))
        self.current = []
        self.redraw()

    def on_motion(self, event):
        if self.current and self.cv_image is not None:
            self.redraw(cursor=(event.x, event.y))

    def on_right_click(self, event):
        # While drawing: remove the last point. Otherwise: delete a finished shape.
        if self.current:
            self.current.pop()
            self.redraw()
            return
        polys = self._polys()
        for i in range(len(polys) - 1, -1, -1):
            pts = [self.denorm_pt(p) for p in polys[i]]
            if self._point_in_poly(event.x, event.y, pts):
                del polys[i]
                self.redraw()
                return

    def cancel_current(self):
        if self.current:
            self.current = []
            self.redraw()

    def on_undo(self):
        if self.current:
            self.current.pop()
        elif self._polys():
            self._polys().pop()
        self.redraw()

    def on_clear(self):
        self.masks[self.cam_var.get()] = []
        self.current = []
        self.redraw()

    @staticmethod
    def _close(a, b, tol=0.01):
        return abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol

    @staticmethod
    def _point_in_poly(x, y, pts):
        inside = False
        n = len(pts)
        j = n - 1
        for i in range(n):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if ((yi > y) != (yj > y)) and \
               (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
                inside = not inside
            j = i
        return inside

    def on_save(self):
        save_masks(self.masks)
        total = sum(len(v) for v in self.masks.values())
        self._set_info(f"Saved {total} rectangle(s) to {MASKS_PATH}.")
        messagebox.showinfo("Saved", f"Masks saved to {MASKS_PATH}.")

    # ---------- helpers ----------
    def _update_count(self):
        n = len(self._polys())
        extra = f"  (+{len(self.current)} pts)" if self.current else ""
        base = self.info.cget("text").split("\n")[0]
        self.info.configure(text=f"{base}\nShapes: {n}{extra}")

    def _set_info(self, text):
        self.info.configure(text=text)
        self._update_count()


if __name__ == "__main__":
    if not os.path.exists(resolve(CONFIG_PATH)):
        print(f"❌ Config not found: {resolve(CONFIG_PATH)}")
        sys.exit(1)
    MaskEditor().mainloop()

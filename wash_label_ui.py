#!/usr/bin/env python3
"""
水洗标生成器 - 独立工具
Usage: python wash_label_ui.py
Dependencies: pip install pillow opencv-python numpy
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os
import sys
import json
import numpy as np

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
except ImportError:
    print("需要安装 Pillow: pip install pillow")
    sys.exit(1)

try:
    import cv2
except ImportError:
    print("需要安装 OpenCV: pip install opencv-python")
    sys.exit(1)


class CareIcons:
    """水洗标图标绘制 - 使用PNG图标库"""

    def __init__(self):
        self.icon_dir = r"E:\code\ai-shop\image"
        self.icons = {}
        self._load_icons()

    def _load_icons(self):
        """加载图标库"""
        icon_files = ["wash_30.png", "no_bleach.png", "no_dry_clean.png"]
        for fname in icon_files:
            fpath = os.path.join(self.icon_dir, fname)
            if os.path.exists(fpath):
                self.icons[fname.replace(".png", "")] = Image.open(fpath)

    def paste_icon(self, img, icon_name, x, y, size=50):
        """粘贴图标到图像，白底转透明"""
        if icon_name in self.icons:
            icon = self.icons[icon_name].convert('RGBA')
            icon_resized = icon.resize((size, size), Image.Resampling.LANCZOS)

            arr = np.array(icon_resized)
            mask = (arr[:, :, 0] > 250) & (arr[:, :, 1] > 250) & (arr[:, :, 2] > 250)
            arr[mask, 3] = 0
            icon_resized = Image.fromarray(arr)

            img.paste(icon_resized, (x, y), icon_resized.split()[3])

    @staticmethod
    def _get_font(size=12):
        """获取字体"""
        font_paths = [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
        for p in font_paths:
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except:
                    pass
        return ImageFont.load_default()

    def draw_wash_30(self, pil_img, x, y, size=50):
        """绘制30°C水洗图标"""
        self.paste_icon(pil_img, "wash_30", x, y, size)

    def draw_no_bleach(self, pil_img, x, y, size=50):
        """绘制不可漂白图标"""
        self.paste_icon(pil_img, "no_bleach", x, y, size)

    def draw_line_dry(self, pil_img, x, y, size=50):
        """绘制自然干燥图标 - 方块内竖线"""
        draw = ImageDraw.Draw(pil_img)
        color = (50, 50, 50)
        s = size // 10
        draw.rectangle([x + 2*s, y + 2*s, x + 8*s, y + 8*s], outline=color, width=2)
        draw.line([x + 5*s, y + 3*s, x + 5*s, y + 7*s], fill=color, width=2)

    def draw_tumble_dry(self, pil_img, x, y, size=50):
        """绘制滚筒烘干图标 - 方块内圆"""
        draw = ImageDraw.Draw(pil_img)
        color = (50, 50, 50)
        s = size // 10
        draw.rectangle([x + 2*s, y + 2*s, x + 8*s, y + 8*s], outline=color, width=2)
        draw.ellipse([x + 3*s, y + 3*s, x + 7*s, y + 7*s], outline=color, width=2)

    def draw_iron_low(self, pil_img, x, y, size=50):
        """绘制低温熨烫图标"""
        draw = ImageDraw.Draw(pil_img)
        color = (50, 50, 50)
        s = size // 10
        pts = [(x + 2*s, y + 8*s), (x + 8*s, y + 8*s), (x + 9*s, y + 2*s),
               (x + 6*s, y + 2*s), (x + 5*s, y + 5*s), (x + 2*s, y + 5*s)]
        draw.polygon(pts, outline=color, fill=(255, 255, 255))
        draw.ellipse([x + 3*s, y + 3*s, x + 4*s, y + 4*s], fill=color)

    def draw_no_dry_clean(self, pil_img, x, y, size=50):
        """绘制不可干洗图标"""
        self.paste_icon(pil_img, "no_dry_clean", x, y, size)


class WashLabelGenerator:
    def __init__(self, width=450, height=600):
        self.width = width
        self.height = height
        self.bg_color = (248, 248, 248)
        self.text_color = (40, 40, 40)
        self.secondary_color = (80, 80, 80)

        font_paths = [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "C:/Windows/Fonts/simsun.ttc",
        ]
        self.font_path = None
        for p in font_paths:
            if os.path.exists(p):
                self.font_path = p
                break

        self.icon = CareIcons()

    def create_label(self, data):
        self.pil_img = Image.new('RGB', (self.width, self.height), self.bg_color)
        self.draw = ImageDraw.Draw(self.pil_img)

        y_offset = 25

        title = data.get("title", "水洗标")
        y_offset = self._draw_text(title, 25, y_offset, size=22, bold=True)
        y_offset += 15

        if data.get("product_name"):
            y_offset = self._draw_text(f"品名：{data['product_name']}", 25, y_offset, size=13)
            y_offset += 8

        y_offset += 8
        self.draw.line([(20, y_offset), (self.width - 20, y_offset)], fill=(180, 180, 180), width=1)
        y_offset += 10

        y_offset = self._draw_care_section(data, y_offset)

        y_offset += 8
        self.draw.line([(20, y_offset), (self.width - 20, y_offset)], fill=(180, 180, 180), width=1)
        y_offset += 8

        y_offset = self._draw_material_section(data, y_offset)

        if y_offset < self.height - 80:
            y_offset += 15
            self.draw.line([(20, y_offset), (self.width - 20, y_offset)], fill=(180, 180, 180), width=1)
            y_offset += 12

        y_offset = self._draw_info_section(data, y_offset)

        self._add_border()

        return np.array(self.pil_img)

    def _add_border(self):
        self.draw.rectangle([5, 5, self.width - 6, self.height - 6], outline=(200, 200, 200), width=1)
        self.draw.rectangle([10, 10, self.width - 11, self.height - 11], outline=(220, 220, 220), width=1)

    def _draw_text(self, text, x, y, size=14, bold=False):
        if not self.font_path or not os.path.exists(self.font_path):
            font = ImageFont.load_default()
        else:
            try:
                font = ImageFont.truetype(self.font_path, size)
            except:
                font = ImageFont.load_default()

        self.draw.text((x, y), text, font=font, fill=self.text_color)
        bbox = self.draw.textbbox((x, y), text, font=font)
        return y + (bbox[3] - bbox[1]) + 3

    def _draw_care_section(self, data, y_offset):
        icon_size = 45
        gap = 8

        wash_30 = data.get("wash_30", True)
        no_bleach = data.get("no_bleach", True)
        line_dry = data.get("line_dry", True)
        no_dry_clean = data.get("no_dry_clean", True)

        x_start = 15
        y_offset += 3

        if wash_30:
            self.icon.draw_wash_30(self.pil_img, x_start, y_offset, icon_size)
            x_start += icon_size + gap

        if no_bleach:
            self.icon.draw_no_bleach(self.pil_img, x_start, y_offset, icon_size)
            x_start += icon_size + gap

        if line_dry:
            self.icon.draw_line_dry(self.pil_img, x_start, y_offset, icon_size)
            x_start += icon_size + gap

        if no_dry_clean:
            self.icon.draw_no_dry_clean(self.pil_img, x_start, y_offset, icon_size)

        return y_offset + icon_size + 5

    def _draw_material_section(self, data, y_offset):
        material_items = []
        if data.get("fabric"):
            material_items.append(("面料", data["fabric"]))
        if data.get("lining"):
            material_items.append(("里料", data["lining"]))
        if data.get("color"):
            material_items.append(("颜色", data["color"]))

        for label, value in material_items:
            line = f"{label}：{value}"
            y_offset = self._draw_text(line, 25, y_offset, size=13)
            y_offset += 3

        return y_offset

    def _draw_info_section(self, data, y_offset):
        if data.get("size"):
            y_offset = self._draw_text(f"尺码：{data['size']}", 25, y_offset, size=13)
            y_offset += 3

        if data.get("standard"):
            y_offset = self._draw_text(f"执行标准：{data['standard']}", 25, y_offset, size=12)
            y_offset += 3

        if data.get("safety_level"):
            y_offset = self._draw_text(f"安全类别：{data['safety_level']}", 25, y_offset, size=12)
            y_offset += 3

        if data.get("wash_instruction"):
            y_offset = self._draw_text(f"洗涤说明：{data['wash_instruction']}", 25, y_offset, size=12)
            y_offset += 3

        if data.get("brand"):
            y_offset = self._draw_text(f"品牌：{data['brand']}", 25, y_offset, size=12)
            y_offset += 2

        if data.get("manufacturer"):
            y_offset = self._draw_text(f"经销商：{data['manufacturer']}", 25, y_offset, size=11)
            y_offset += 2

        if data.get("address"):
            y_offset = self._draw_text(f"地址：{data['address']}", 25, y_offset, size=11)

        return y_offset

    def save_image(self, img, path):
        pil_img = Image.fromarray(img)
        pil_img.save(path)


class WashLabelUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("水洗标生成器")
        self.root.geometry("750x750")
        self.root.resizable(True, True)

        self.generator = WashLabelGenerator()
        self.current_image = None

        self._create_widgets()

    def _create_widgets(self):
        left_frame = ttk.Frame(self.root, padding=10)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)

        ttk.Label(left_frame, text="水洗标信息", font=("微软雅黑", 14, "bold")).pack(pady=10)

        size_frame = ttk.Frame(left_frame)
        size_frame.pack(fill=tk.X, pady=5)
        ttk.Label(size_frame, text="尺寸：", width=12).pack(side=tk.LEFT)
        ttk.Label(size_frame, text="宽").pack(side=tk.LEFT)
        self.width_var = tk.StringVar(value="450")
        ttk.Entry(size_frame, textvariable=self.width_var, width=8).pack(side=tk.LEFT, padx=2)
        ttk.Label(size_frame, text="× 高").pack(side=tk.LEFT, padx=(5, 2))
        self.height_var = tk.StringVar(value="600")
        ttk.Entry(size_frame, textvariable=self.height_var, width=8).pack(side=tk.LEFT, padx=2)
        ttk.Label(size_frame, text="像素").pack(side=tk.LEFT)

        self.entries = {}
        fields = [
            ("title", "标题"),
            ("product_name", "品名"),
            ("fabric", "面料"),
            ("lining", "里料"),
            ("color", "颜色"),
            ("size", "尺码"),
            ("standard", "执行标准"),
            ("safety_level", "安全类别"),
            ("wash_instruction", "洗涤说明"),
            ("brand", "品牌"),
            ("manufacturer", "经销商"),
            ("address", "地址"),
        ]

        for key, label in fields:
            frame = ttk.Frame(left_frame)
            frame.pack(fill=tk.X, pady=2)
            ttk.Label(frame, text=f"{label}：", width=12).pack(side=tk.LEFT)
            entry = ttk.Entry(frame, width=30)
            entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self.entries[key] = entry

        care_frame = ttk.LabelFrame(left_frame, text="护理图标", padding=10)
        care_frame.pack(fill=tk.X, pady=10)

        self.care_vars = {}
        for name, label in [
            ("wash_30", "30°C水洗"),
            ("no_bleach", "不可漂白"),
            ("line_dry", "悬挂晾干"),
            ("no_dry_clean", "不可干洗")
        ]:
            var = tk.BooleanVar(value=True)
            self.care_vars[name] = var
            ttk.Checkbutton(care_frame, text=label, variable=var).pack(side=tk.LEFT, padx=5)

        btn_frame = ttk.Frame(left_frame, padding=10)
        btn_frame.pack(pady=15)

        ttk.Button(btn_frame, text="生成预览", command=self.generate).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="保存图片", command=self.save).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清空", command=self.clear).pack(side=tk.LEFT, padx=5)

        template_frame = ttk.LabelFrame(left_frame, text="模板管理", padding=10)
        template_frame.pack(fill=tk.X, pady=10)

        self.template_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
        os.makedirs(self.template_dir, exist_ok=True)

        template_top = ttk.Frame(template_frame)
        template_top.pack(fill=tk.X)
        ttk.Label(template_top, text="模板名称：").pack(side=tk.LEFT)
        self.template_name_var = tk.StringVar()
        ttk.Entry(template_top, textvariable=self.template_name_var, width=20).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=True)

        template_btn_top = ttk.Frame(template_frame)
        template_btn_top.pack(fill=tk.X, pady=5)
        ttk.Button(template_btn_top, text="保存当前为模板", command=self.save_template).pack(side=tk.LEFT, padx=3)
        ttk.Button(template_btn_top, text="加载模板", command=self.load_template).pack(side=tk.LEFT, padx=3)
        ttk.Button(template_btn_top, text="删除模板", command=self.delete_template).pack(side=tk.LEFT, padx=3)

        self.template_listbox = tk.Listbox(template_frame, height=4, font=("微软雅黑", 9))
        self.template_listbox.pack(fill=tk.X, pady=5)
        self.template_listbox.bind("<Double-Button-1>", lambda e: self.load_template())
        self.update_template_list()

        right_frame = ttk.Frame(self.root, padding=10)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        ttk.Label(right_frame, text="预览效果", font=("微软雅黑", 12)).pack(pady=5)

        self.canvas = tk.Canvas(right_frame, bg="#cccccc", width=470, height=620)
        self.canvas.pack(pady=10)

        self.image_id = None

    def generate(self):
        try:
            width = int(self.width_var.get())
            height = int(self.height_var.get())
            if width < 100 or height < 100:
                messagebox.showwarning("提示", "尺寸最小为100像素")
                return
        except ValueError:
            messagebox.showwarning("提示", "请输入有效的数字")
            return

        self.generator = WashLabelGenerator(width=width, height=height)

        data = {key: entry.get().strip() for key, entry in self.entries.items()}
        for name, var in self.care_vars.items():
            data[name] = var.get()

        img = self.generator.create_label(data)
        self.current_image = img
        self._show_image(img)

    def _show_image(self, img):
        pil_img = Image.fromarray(img)
        canvas_w, canvas_h = 470, 620
        scale = min(canvas_w / pil_img.width, canvas_h / pil_img.height)
        new_w = int(pil_img.width * scale)
        new_h = int(pil_img.height * scale)
        pil_img = pil_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        self.photo = ImageTk.PhotoImage(pil_img)

        if self.image_id:
            self.canvas.delete(self.image_id)

        x = (canvas_w - pil_img.width) // 2
        y = (canvas_h - pil_img.height) // 2
        self.image_id = self.canvas.create_image(x, y, anchor=tk.NW, image=self.photo)

    def save(self):
        if self.current_image is None:
            messagebox.showwarning("提示", "请先生成预览")
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG图片", "*.png"), ("JPEG图片", "*.jpg")],
            title="保存水洗标"
        )

        if path:
            try:
                self.generator.save_image(self.current_image, path)
                messagebox.showinfo("成功", f"图片已保存到：\n{path}")
            except Exception as e:
                messagebox.showerror("错误", f"保存失败：{str(e)}")

    def update_template_list(self):
        self.template_listbox.delete(0, tk.END)
        if os.path.exists(self.template_dir):
            for fname in sorted(os.listdir(self.template_dir)):
                if fname.endswith(".json"):
                    self.template_listbox.insert(tk.END, fname[:-5])

    def save_template(self):
        name = self.template_name_var.get().strip()
        if not name:
            messagebox.showwarning("提示", "请输入模板名称")
            return

        template_data = {
            "width": int(self.width_var.get()),
            "height": int(self.height_var.get()),
            "title": self.entries["title"].get().strip(),
            "product_name": self.entries["product_name"].get().strip(),
            "fabric": self.entries["fabric"].get().strip(),
            "lining": self.entries["lining"].get().strip(),
            "color": self.entries["color"].get().strip(),
            "size": self.entries["size"].get().strip(),
            "standard": self.entries["standard"].get().strip(),
            "safety_level": self.entries["safety_level"].get().strip(),
            "wash_instruction": self.entries["wash_instruction"].get().strip(),
            "brand": self.entries["brand"].get().strip(),
            "manufacturer": self.entries["manufacturer"].get().strip(),
            "address": self.entries["address"].get().strip(),
            "wash_30": self.care_vars["wash_30"].get(),
            "no_bleach": self.care_vars["no_bleach"].get(),
            "line_dry": self.care_vars["line_dry"].get(),
            "no_dry_clean": self.care_vars["no_dry_clean"].get(),
        }

        path = os.path.join(self.template_dir, f"{name}.json")
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(template_data, f, ensure_ascii=False, indent=2)
            self.update_template_list()
            for i, item in enumerate(self.template_listbox.get(0, tk.END)):
                if item == name:
                    self.template_listbox.selection_set(i)
                    self.template_listbox.activate(i)
                    break
            messagebox.showinfo("成功", f"模板已保存：{name}")
        except Exception as e:
            messagebox.showerror("错误", f"保存模板失败：{str(e)}")

    def load_template(self):
        selection = self.template_listbox.curselection()
        if not selection:
            messagebox.showwarning("提示", "请先选择一个模板")
            return

        name = self.template_listbox.get(selection[0])
        path = os.path.join(self.template_dir, f"{name}.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.width_var.set(str(data.get("width", 450)))
            self.height_var.set(str(data.get("height", 600)))
            self.entries["title"].delete(0, tk.END)
            self.entries["title"].insert(0, data.get("title", ""))
            self.entries["product_name"].delete(0, tk.END)
            self.entries["product_name"].insert(0, data.get("product_name", ""))
            self.entries["fabric"].delete(0, tk.END)
            self.entries["fabric"].insert(0, data.get("fabric", ""))
            self.entries["lining"].delete(0, tk.END)
            self.entries["lining"].insert(0, data.get("lining", ""))
            self.entries["color"].delete(0, tk.END)
            self.entries["color"].insert(0, data.get("color", ""))
            self.entries["size"].delete(0, tk.END)
            self.entries["size"].insert(0, data.get("size", ""))
            self.entries["standard"].delete(0, tk.END)
            self.entries["standard"].insert(0, data.get("standard", ""))
            self.entries["safety_level"].delete(0, tk.END)
            self.entries["safety_level"].insert(0, data.get("safety_level", ""))
            self.entries["wash_instruction"].delete(0, tk.END)
            self.entries["wash_instruction"].insert(0, data.get("wash_instruction", ""))
            self.entries["brand"].delete(0, tk.END)
            self.entries["brand"].insert(0, data.get("brand", ""))
            self.entries["manufacturer"].delete(0, tk.END)
            self.entries["manufacturer"].insert(0, data.get("manufacturer", ""))
            self.entries["address"].delete(0, tk.END)
            self.entries["address"].insert(0, data.get("address", ""))
            self.care_vars["wash_30"].set(data.get("wash_30", True))
            self.care_vars["no_bleach"].set(data.get("no_bleach", True))
            self.care_vars["line_dry"].set(data.get("line_dry", True))
            self.care_vars["no_dry_clean"].set(data.get("no_dry_clean", True))
            self.template_name_var.set(name)
            messagebox.showinfo("成功", f"已加载模板：{name}")
        except Exception as e:
            messagebox.showerror("错误", f"加载模板失败：{str(e)}")

    def delete_template(self):
        selection = self.template_listbox.curselection()
        if not selection:
            messagebox.showwarning("提示", "请先选择一个模板")
            return

        name = self.template_listbox.get(selection[0])
        path = os.path.join(self.template_dir, f"{name}.json")
        if messagebox.askyesno("确认", f"确定要删除模板「{name}」吗？"):
            try:
                os.remove(path)
                self.update_template_list()
                messagebox.showinfo("成功", f"模板已删除：{name}")
            except Exception as e:
                messagebox.showerror("错误", f"删除模板失败：{str(e)}")

    def clear(self):
        for entry in self.entries.values():
            entry.delete(0, tk.END)
        for var in self.care_vars.values():
            var.set(True)
        self.current_image = None
        if self.image_id:
            self.canvas.delete(self.image_id)
            self.image_id = None

    def run(self):
        self.root.mainloop()


def main():
    print("启动水洗标生成器...")
    app = WashLabelUI()
    app.run()


if __name__ == "__main__":
    main()

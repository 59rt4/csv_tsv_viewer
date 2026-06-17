import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tksheet import Sheet
import polars as pl
import os


class FastCSVViewer:
    def __init__(self, root):
        self.root = root
        self.root.title("CSV/TSV Viewer")
        self.root.geometry("1800x900")

        self.lazy_df = None
        self.filtered_df = None
        self.columns = []

        self.filter_entries = {}
        self.filter_modes = {}

        self.current_sort_column = None
        self.current_sort_ascending = True

        self.create_ui()

    def create_ui(self):
        top = ttk.Frame(self.root)
        top.pack(fill="x", padx=5, pady=5)

        ttk.Button(top, text="Open CSV/TSV", command=self.open_file).pack(side="left", padx=5)
        ttk.Button(top, text="Apply Filters", command=self.apply_filters).pack(side="left", padx=5)
        ttk.Button(top, text="Clear Filters", command=self.clear_filters).pack(side="left", padx=5)

        self.info_label = ttk.Label(top, text="")
        self.info_label.pack(side="left", padx=20)

        filter_container = ttk.LabelFrame(self.root, text="Column Filters")
        filter_container.pack(fill="x", padx=5, pady=5)

        self.filter_canvas = tk.Canvas(filter_container, height=180)
        self.filter_canvas.pack(fill="x", side="top")

        hscroll = ttk.Scrollbar(
            filter_container,
            orient="horizontal",
            command=self.filter_canvas.xview
        )
        hscroll.pack(fill="x")

        self.filter_canvas.configure(xscrollcommand=hscroll.set)

        self.filter_frame = ttk.Frame(self.filter_canvas)

        self.filter_canvas.create_window(
            (0, 0),
            window=self.filter_frame,
            anchor="nw"
        )

        self.filter_frame.bind(
            "<Configure>",
            lambda e: self.filter_canvas.configure(
                scrollregion=self.filter_canvas.bbox("all")
            )
        )

        self.sheet = Sheet(
            self.root,
            show_x_scrollbar=True,
            show_y_scrollbar=True
        )

        self.sheet.enable_bindings()
        self.sheet.pack(fill="both", expand=True)

    def open_file(self):
        path = filedialog.askopenfilename(
            filetypes=[
                ("CSV/TSV Files", "*.csv *.tsv"),
                ("All Files", "*.*")
            ]
        )

        if not path:
            return

        try:
            ext = os.path.splitext(path)[1].lower()
            separator = "\t" if ext == ".tsv" else ","

            self.lazy_df = pl.scan_csv(
                path,
                separator=separator,
                infer_schema_length=10000,
                ignore_errors=True
            )

            schema = self.lazy_df.collect_schema()
            self.columns = list(schema.names())

            self.current_sort_column = None
            self.current_sort_ascending = True

            self.build_filter_ui()

            self.filtered_df = self.lazy_df.collect()

            self.refresh_sheet()


        except Exception as e:
            messagebox.showerror("Error", str(e))

    def build_filter_ui(self):
        for widget in self.filter_frame.winfo_children():
            widget.destroy()

        self.filter_entries.clear()
        self.filter_modes.clear()

        for idx, col in enumerate(self.columns):
            frame = ttk.Frame(self.filter_frame)
            frame.grid(
                row=0,
                column=idx,
                padx=5,
                pady=5,
                sticky="n"
            )

            ttk.Label(
                frame,
                text=col,
                width=20
            ).pack()

            ent = ttk.Entry(
                frame,
                width=20
            )
            ent.pack()

            ent.bind(
                "<Return>",
                lambda e: self.apply_filters()
            )

            mode = tk.StringVar(
                value="contains_and"
            )

            ttk.Radiobutton(
                frame,
                text="Contains AND",
                variable=mode,
                value="contains_and"
            ).pack(anchor="w")

            ttk.Radiobutton(
                frame,
                text="Contains OR",
                variable=mode,
                value="contains_or"
            ).pack(anchor="w")

            ttk.Radiobutton(
                frame,
                text="Exact",
                variable=mode,
                value="exact"
            ).pack(anchor="w")

            self.filter_entries[col] = ent
            self.filter_modes[col] = mode

            sort_frame = ttk.Frame(frame)
            sort_frame.pack(fill="x", pady=(5, 0))

            ttk.Button(
                sort_frame,
                text="ASC",
                command=lambda c=col:
                    self.sort_column(c, True)
            ).pack(side="left", expand=True, fill="x")

            ttk.Button(
                sort_frame,
                text="DESC",
                command=lambda c=col:
                    self.sort_column(c, False)
            ).pack(side="left", expand=True, fill="x")

            ttk.Button(
                frame,
                text="Clear Sort",
                command=self.clear_sort
            ).pack(fill="x", pady=(2, 0))

    def build_filtered_lazyframe(self):
        lf = self.lazy_df

        conditions = []

        for col, entry in self.filter_entries.items():
            value = entry.get().strip()

            if value == "":
                continue

            mode = self.filter_modes[col].get()
            if mode == "exact":

                cond = (
                    pl.col(col)
                    .cast(pl.Utf8)
                    == value
                )

            elif mode == "contains_and":

                keywords = self.split_keywords(value)

                if not keywords:
                    continue

                cond = (
                    pl.col(col)
                    .cast(pl.Utf8)
                    .str.contains(
                        keywords[0],
                        literal=True
                    )
                )

                for kw in keywords[1:]:

                    cond &= (
                        pl.col(col)
                        .cast(pl.Utf8)
                        .str.contains(
                            kw,
                            literal=True
                        )
                    )

            elif mode == "contains_or":

                keywords = self.split_keywords(value)

                if not keywords:
                    continue

                cond = (
                    pl.col(col)
                    .cast(pl.Utf8)
                    .str.contains(
                        keywords[0],
                        literal=True
                    )
                )

                for kw in keywords[1:]:

                    cond |= (
                        pl.col(col)
                        .cast(pl.Utf8)
                        .str.contains(
                            kw,
                            literal=True
                        )
                    )

            else:
                continue

            conditions.append(cond)

        if conditions:
            expr = conditions[0]

            for cond in conditions[1:]:
                expr = expr & cond

            lf = lf.filter(expr)

        if self.current_sort_column:
            lf = lf.sort(
                self.current_sort_column,
                descending=not self.current_sort_ascending
            )

        return lf

    def apply_filters(self):
        if self.lazy_df is None:
            return

        try:
            lf = self.build_filtered_lazyframe()
            self.filtered_df = lf.collect()
            self.refresh_sheet()

        except Exception as e:
            messagebox.showerror("Filter Error", str(e))

    def clear_filters(self):
        for entry in self.filter_entries.values():
            entry.delete(0, tk.END)

        for mode in self.filter_modes.values():
            mode.set("contains_and")

        self.current_sort_column = None
        self.current_sort_ascending = True

        if self.lazy_df is None:
            return

        self.filtered_df = self.lazy_df.collect()
        self.refresh_sheet()

    def sort_column(self, column_name, ascending):

        self.current_sort_column = column_name
        self.current_sort_ascending = ascending

        self.apply_filters()

    def clear_sort(self):

        self.current_sort_column = None
        self.current_sort_ascending = True

        self.apply_filters()

    def split_keywords(self, value):

        return [
            k
            for k in value.replace("　", " ").split()
            if k.strip()
        ]

    def refresh_sheet(self):

        if self.filtered_df is None:
            return

        df = self.filtered_df.fill_null("")

        data = [
            [
                "" if v is None else str(v)
                for v in row
            ]
            for row in df.rows()
        ]

        self.sheet.set_sheet_data(data)

        try:
            self.sheet.headers(df.columns)
        except Exception:
            pass

        try:
            self.sheet.redraw()
        except Exception:
            try:
                self.sheet.refresh()
            except Exception:
                pass

        text = (
            f"Rows: {df.height:,}    "
            f"Columns: {df.width:,}"
        )

        if self.current_sort_column:

            text += (
                f"    Sort: "
                f"{self.current_sort_column} "
                f"({'ASC' if self.current_sort_ascending else 'DESC'})"
            )

        self.info_label.config(text=text)


def main():
    root = tk.Tk()
    FastCSVViewer(root)
    root.mainloop()


if __name__ == "__main__":
    main()

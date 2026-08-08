import re

with open('ui/app_ui.py', 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update SkillMapTab initialization
text = re.sub(r'self._skillmap_tab = SkillMapTab\(\s*parent\s*=\s*self._notebook,\s*skill_index\s*=\s*self._skill_index,\s*start_crawl_fn\s*=\s*self._start_skillmap_crawl,\s*\)', 'self._skillmap_tab = SkillMapTab(\n            parent         = self._notebook,\n            skill_index    = self._skill_index,\n        )', text, flags=re.DOTALL)

# 2. Add Reset Data button
btn_code = '''
        # Stop button
        self._stop_btn = tk.Button(
            btns_frame, text="Stop", command=self._on_stop_crawl,
            bg=_RED, fg="white", font=("Segoe UI", 9, "bold"),
            relief="flat", padx=12, state=tk.DISABLED,
        )
        self._stop_btn.pack(side=tk.LEFT, padx=4)

        # Reset button
        self._reset_btn = tk.Button(
            btns_frame, text="Reset Data", command=self._on_reset_data,
            bg=_BORDER, fg=_TEXT, font=("Segoe UI", 9),
            relief="flat", padx=12,
        )
        self._reset_btn.pack(side=tk.LEFT, padx=4)
'''
text = re.sub(r'        # Stop button.*?self\._stop_btn\.pack\(side=tk\.LEFT,\s*padx=4\)', btn_code.strip(), text, flags=re.DOTALL)

# 3. Add _on_reset_data method
reset_method = '''
    def _on_reset_data(self) -> None:
        """Clear all search indexes, skill maps, and UI state."""
        import tkinter.messagebox as messagebox
        if self._is_crawling:
            messagebox.showwarning("Crawler Running", "Please stop the crawler before resetting data.")
            return
            
        if messagebox.askyesno("Reset Data", "Are you sure you want to clear all indexed data and logs?"):
            self._indexer.clear()
            if self._skill_index:
                self._skill_index.reset()
                
            self._clear_log()
            self._results_listbox.delete(0, tk.END)
            self._result_count_var.set("No search yet.")
            self._pages_count_var.set("Pages crawled: 0 | Keywords indexed: 0")
            self._adaptive_stats_var.set("")
            self._status_var.set("Ready — Data has been reset.")
            
            if hasattr(self, "_skillmap_tab"):
                self._skillmap_tab.clear_view()

    def _on_start_crawl(self) -> None:'''

text = re.sub(r'    def _on_start_crawl\(self\) -> None:', reset_method.lstrip('\n'), text, flags=re.DOTALL)

# 4. Remove _start_skillmap_crawl method
text = re.sub(r'    def _start_skillmap_crawl\(self, seed_url: str, max_depth: int.*?reset_skill_index: bool = False,\s*\) -> None:.*?(?=    def _on_start_crawl\(self\) -> None:)', '', text, flags=re.DOTALL)

with open('ui/app_ui.py', 'w', encoding='utf-8') as f:
    f.write(text)

"""Operatör popup'ları ([manual] ask / confirm). Masaüstünde pencere (tkinter), yoksa konsol.

    [manual]
    ask = "dev.popups:ask"              # adım: metni gösterir, Tamam'a basılınca döner
    confirm = "dev.popups:confirm"      # soru: Evet -> True

Laboratuvarın kendi popup fonksiyonları varsa onları verin; imza aynı: ask(text), confirm(question) -> bool.
"""


def _window():
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        return root, messagebox
    except Exception:                       # ekran yok (sunucu, CI): konsol
        return None, None


def ask(text: str) -> None:
    root, box = _window()
    if box is None:
        input(f"[operatör] {text} (Enter) ")
        return
    box.showinfo("Operatör adımı", text, parent=root)
    root.destroy()


def confirm(question: str) -> bool:
    root, box = _window()
    if box is None:
        return input(f"[operatör] {question} (e/h) ").strip().lower() in ("e", "evet", "y", "yes")
    answer = box.askyesno("Operatör sorusu", question, parent=root)
    root.destroy()
    return bool(answer)

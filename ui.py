import ctypes
import tkinter as tk
import winreg
from tkinter import messagebox
from tkinter import font as tkfont
from PIL import Image, ImageDraw, ImageFont, ImageTk


def _formatar_reais(valor):
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _formatar_numerico(valor):
    """Valor puro para colar em calculadora: sem separador de milhar, vírgula decimal."""
    return f"{valor:.2f}".replace(".", ",")


def _copiar_para_clipboard(root, texto):
    """
    Copia pelo clipboard do próprio tkinter (~2ms), usando o `root` — que vive
    enquanto o app está na bandeja — e não o popup, que é destruído ao fechar.

    Medido: o `clip.exe` do Windows custava ~310ms sob pythonw (sem console, o
    Windows precisa alocar um) e chegava a segundos com antivírus escaneando o
    processo novo, travando a UI durante a cópia.
    """
    root.clipboard_clear()
    root.clipboard_append(texto)


def criar_icone():
    """Gera ícone para o system tray: cifrão branco sobre fundo verde."""
    img = Image.new("RGB", (64, 64), color=(25, 110, 55))
    draw = ImageDraw.Draw(img)

    # Fonte grande para o cifrão ficar legível mesmo reduzido a 16×16
    fonte = None
    for caminho in (r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf"):
        try:
            fonte = ImageFont.truetype(caminho, 46)
            break
        except Exception:
            continue

    if fonte is not None:
        # Centraliza o "R$" usando a caixa do texto
        cx, cy = 32, 30
        try:
            l, t, r, b = draw.textbbox((0, 0), "R$", font=fonte)
            draw.text((cx - (r - l) / 2 - l, cy - (b - t) / 2 - t), "R$",
                      fill="white", font=fonte)
        except Exception:
            draw.text((8, 10), "R$", fill="white", font=fonte)
    else:
        draw.rectangle([4, 4, 60, 60], outline="white", width=3)
        draw.text((14, 18), "SP", fill="white")

    return img


# ── Popup de totais (visual minimalista, inspirado na Apple) ─────────────────

_NOMES = {"credito": "Crédito", "debito": "Débito", "pix": "Pix"}

# Cores de sistema da Apple, nos temas claro e escuro
_TEMAS = {
    "claro":  {"fundo": "#f5f5f7", "cartao": "#ffffff", "realce": "#ececee",
               "texto": "#1d1d1f", "apagado": "#86868b", "linha": "#e5e5ea",
               "azul": "#007aff", "vermelho": "#ff3b30", "verde": "#34c759"},
    "escuro": {"fundo": "#1c1c1e", "cartao": "#2c2c2e", "realce": "#3a3a3c",
               "texto": "#f5f5f7", "apagado": "#98989d", "linha": "#3a3a3c",
               "azul": "#0a84ff", "vermelho": "#ff453a", "verde": "#30d158"},
}


def _tema_do_windows():
    """'claro' ou 'escuro', conforme o tema de aplicativos do Windows."""
    try:
        chave = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        with chave:
            claro = winreg.QueryValueEx(chave, "AppsUseLightTheme")[0]
        return "claro" if claro else "escuro"
    except OSError:
        return "claro"


def _pintar_barra_titulo(top, cor, escuro):
    """Deixa a barra de título da mesma cor do fundo (efeito só no Windows 11)."""
    try:
        top.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(top.winfo_id())
        r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
        for atributo, valor in ((20, int(escuro)),                 # modo escuro
                                (35, r | (g << 8) | (b << 16))):   # cor (BGR)
            v = ctypes.c_int(valor)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, atributo, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass  # é só estética: em Windows antigo a barra fica padrão


def _retangulo_redondo(master, largura, altura, raio, cor, fundo):
    """
    Imagem de um retângulo de cantos arredondados. O Canvas do tkinter não
    suaviza bordas, então desenha 4x maior no Pillow e reduz.
    """
    k = 4
    img = Image.new("RGB", (largura * k, altura * k), fundo)
    ImageDraw.Draw(img).rounded_rectangle(
        [0, 0, largura * k - 1, altura * k - 1], radius=raio * k, fill=cor)
    return ImageTk.PhotoImage(img.resize((largura, altura), Image.LANCZOS), master=master)


def mostrar_popup_totais(root, totais, callback_zerar=None):
    """Abre popup de totais como Toplevel sobre o root existente."""
    nome_tema = _tema_do_windows()
    c = _TEMAS[nome_tema]

    top = tk.Toplevel(root)
    top.withdraw()  # só aparece depois de montado e posicionado (sem piscar)
    top.title("Soma por Print")
    top.resizable(False, False)
    top.attributes("-topmost", True)
    top.configure(bg=c["fundo"])

    # Escala do monitor: todas as medidas abaixo são em pixels a 100%
    escala = top.winfo_fpixels("1i") / 96

    def px(n):
        return round(n * escala)

    familias = set(tkfont.families(top))
    familia = next((f for f in ("SF Pro Display", "Segoe UI Variable Display")
                    if f in familias), "Segoe UI")

    def fonte(tam, peso="normal"):
        # tamanho negativo = pixels
        return tkfont.Font(top, family=familia, size=-px(tam), weight=peso)

    f_rotulo, f_total = fonte(13), fonte(38, "bold")
    f_linha, f_valor, f_botao = fonte(15), fonte(15, "bold"), fonte(14, "bold")

    margem, alt_linha, topo_cartao, alt_botao = 20, 48, 116, 36
    alt_cartao = alt_linha * len(totais)
    y_botoes = topo_cartao + alt_cartao + 18
    total_geral = sum(totais.values())

    # Alarga a janela se o total for grande demais para a largura padrão
    largura = max(px(320), f_total.measure(_formatar_reais(total_geral)) + px(2 * margem + 40))
    altura = px(y_botoes + alt_botao + margem)

    tela = tk.Canvas(top, width=largura, height=altura, bg=c["fundo"], highlightthickness=0)
    tela.pack()
    top._imagens = []  # o Tk não segura referência das imagens

    def caixa(x, y, w, h, raio, cor, fundo, **opcoes):
        img = _retangulo_redondo(top, w, h, raio, cor, fundo)
        top._imagens.append(img)
        return tela.create_image(x, y, image=img, anchor="nw", **opcoes)

    def clicavel(tag, comando, ao_entrar, ao_sair):
        def entrar(_):
            tela.config(cursor="hand2")
            ao_entrar()

        def sair(_):
            tela.config(cursor="")
            ao_sair()

        tela.tag_bind(tag, "<Enter>", entrar)
        tela.tag_bind(tag, "<Leave>", sair)
        tela.tag_bind(tag, "<ButtonRelease-1>", lambda _: comando())

    # ── Total em destaque (clique copia) ──
    meio = largura // 2
    rotulo = tela.create_text(meio, px(28), text="Total", font=f_rotulo,
                              fill=c["apagado"], tags="total")
    tela.create_text(meio, px(66), text=_formatar_reais(total_geral), font=f_total,
                     fill=c["texto"], tags="total")

    def copiar_total():
        _copiar_para_clipboard(root, _formatar_numerico(total_geral))
        tela.itemconfig(rotulo, text="Copiado ✓", fill=c["verde"])
        tela.after(900, lambda: tela.itemconfig(rotulo, text="Total", fill=c["apagado"]))

    clicavel("total", copiar_total,
             lambda: tela.itemconfig(rotulo, fill=c["azul"]),
             lambda: tela.itemconfig(rotulo, fill=c["apagado"]))

    # ── Cartão com uma linha por categoria (clique copia) ──
    x0, larg_cartao = px(margem), largura - 2 * px(margem)
    caixa(x0, px(topo_cartao), larg_cartao, px(alt_cartao), px(12), c["cartao"], c["fundo"])

    def linha(i, categoria, valor):
        tag = f"linha{i}"
        y = px(topo_cartao + i * alt_linha)
        cy = y + px(alt_linha) // 2
        realce = caixa(x0 + px(4), y + px(4), larg_cartao - px(8), px(alt_linha - 8),
                       px(8), c["realce"], c["cartao"], state="hidden")
        # Área clicável da linha inteira (retângulo sem cor)
        area = tela.create_rectangle(x0 + px(4), y + px(4), x0 + larg_cartao - px(4),
                                     y + px(alt_linha - 4), outline="", fill=c["cartao"], tags=tag)
        tela.tag_lower(area, realce)
        tela.create_text(x0 + px(16), cy, anchor="w", font=f_linha, fill=c["texto"],
                         text=_NOMES.get(categoria, categoria.capitalize()), tags=tag)
        direita = x0 + larg_cartao - px(16)
        tela.create_text(direita - px(26), cy, anchor="e", font=f_valor,
                         fill=c["texto"], text=_formatar_reais(valor), tags=tag)

        # Ícone de copiar (duas folhas), trocado por ✓ depois do clique
        ix, lado, desl = direita - px(13), px(9), px(3)
        icone = f"icone{i}"
        for dx, dy in ((desl, 0), (0, desl)):
            tela.create_rectangle(ix + dx, cy - px(6) + dy, ix + dx + lado,
                                  cy - px(6) + dy + lado, outline=c["apagado"],
                                  width=max(1, px(1)), tags=(tag, icone))
        visto = tela.create_text(direita - px(7), cy, text="✓", font=f_valor,
                                 fill=c["verde"], state="hidden", tags=tag)

        def copiar():
            _copiar_para_clipboard(root, _formatar_numerico(valor))
            tela.itemconfig(icone, state="hidden")
            tela.itemconfig(visto, state="normal")

            def voltar():
                tela.itemconfig(visto, state="hidden")
                tela.itemconfig(icone, state="normal")
            tela.after(900, voltar)

        # O realce fica sob os textos, mas também precisa responder ao mouse
        tela.addtag_withtag(tag, realce)
        clicavel(tag, copiar,
                 lambda: tela.itemconfig(realce, state="normal"),
                 lambda: tela.itemconfig(realce, state="hidden"))

        if i:
            tela.create_line(x0 + px(16), y, x0 + larg_cartao, y, fill=c["linha"])

    for i, (categoria, valor) in enumerate(totais.items()):
        linha(i, categoria, valor)

    # ── Botões ──
    def zerar():
        if callback_zerar:
            callback_zerar()
        top.destroy()

    larg_botao = (larg_cartao - px(10)) // 2

    def botao(tag, x, texto, cor_texto, cor_fundo, comando):
        y = px(y_botoes)
        caixa(x, y, larg_botao, px(alt_botao), px(10), cor_fundo, c["fundo"], tags=tag)
        item = tela.create_text(x + larg_botao // 2, y + px(alt_botao) // 2, text=texto,
                                font=f_botao, fill=cor_texto, tags=tag)
        clicavel(tag, comando,
                 lambda: tela.move(item, 0, -1),
                 lambda: tela.move(item, 0, 1))

    botao("zerar", x0, "Zerar", c["vermelho"], c["cartao"], zerar)
    botao("fechar", x0 + larg_cartao - larg_botao, "OK", "#ffffff", c["azul"], top.destroy)

    top.bind("<Escape>", lambda _: top.destroy())
    top.bind("<Return>", lambda _: top.destroy())

    # Geometria calculada pelo conteúdo (respeita o DPI), centralizada
    x = (top.winfo_screenwidth() - largura) // 2
    y = (top.winfo_screenheight() - altura) // 2
    top.geometry(f"{largura}x{altura}+{x}+{y}")
    _pintar_barra_titulo(top, c["fundo"], nome_tema == "escuro")
    top.deiconify()
    top.focus_force()


def mostrar_erro(root, mensagem):
    messagebox.showerror("Soma por Print — Erro", mensagem, parent=root)


def mostrar_aviso(root, mensagem):
    messagebox.showwarning("Soma por Print", mensagem, parent=root)
